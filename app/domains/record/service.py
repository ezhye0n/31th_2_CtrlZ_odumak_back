from sqlalchemy.ext.asyncio import AsyncSession

from app.common.exceptions import Conflict, Forbidden, NotFound
from app.domains.record.models import Bookrecord, BookrecordTrace
from app.domains.record.repository import RecordRepository
from app.domains.record.schemas import MyTraceItem, RecordDetailResponse, TopScene


class RecordService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = RecordRepository(db)

    async def _check_room_member(self, member_id: int, room_id: int) -> None:
        room_member = await self.repo.get_room_member(room_id, member_id)
        if room_member is None:
            raise Forbidden("NOT_ROOM_MEMBER", "독서방 참여자만 이용할 수 있습니다.")

    async def create_record(self, member_id: int, room_id: int) -> tuple[int, bool]:
        """S-54-1(100번): 교환독서 기록 생성. (record_id, created 여부) 반환."""
        room = await self.repo.get_room(room_id)
        if room is None:
            raise NotFound("ROOM_NOT_FOUND", "요청한 독서방을 찾을 수 없습니다.")

        await self._check_room_member(member_id, room_id)

        if room.status != "CLOSED":
            raise Conflict("ROOM_NOT_CLOSED", "종료되지 않은 독서방은 기록을 생성할 수 없습니다.")

        # 이미 생성된 기록이 있으면 기존 기록 반환 (200 OK)
        existing = await self.repo.get_by_room_id(room_id)
        if existing is not None:
            return existing.record_id, False

        top_chapter, memo_count = await self.repo.get_top_chapter_by_memos(room_id)

        # TODO: 65번 AI 요약 로직 연동 (AI 비활성/생성 실패 시 None)
        ai_summary: str | None = None

        record = Bookrecord(
            bookroom_id=room_id,
            top_scene_chapter=top_chapter,
            top_scene_memo_count=memo_count,
            ai_summary=ai_summary,
        )
        self.repo.add(record)
        await self.db.flush()  # record_id 발급

        # 요청자의 메모를 BookrecordTrace에 흔적으로 저장
        my_memos = await self.repo.list_member_memos(room_id, member_id)
        for memo in my_memos:
            self.repo.add(
                BookrecordTrace(
                    record_id=record.record_id,
                    member_id=member_id,
                    content=memo.content,
                    image_url=getattr(memo, "image_url", "") or "",
                )
            )

        await self.db.commit()
        return record.record_id, True

    async def get_record(self, member_id: int, room_id: int) -> RecordDetailResponse:
        """S-54-2(101번): 생성된 교환독서 기록 조회."""
        await self._check_room_member(member_id, room_id)

        record = await self.repo.get_by_room_id(room_id)
        if record is None:
            raise NotFound("RECORD_NOT_FOUND", "요청한 기록을 찾을 수 없습니다.")

        traces = await self.repo.list_traces_by_member(record.record_id, member_id)
        return RecordDetailResponse(
            record_id=record.record_id,
            top_scene=TopScene(
                chapter=record.top_scene_chapter,
                memo_count=record.top_scene_memo_count,
            ),
            my_traces=[
                MyTraceItem(
                    trace_id=t.trace_id,
                    content=t.content,
                    image_url=t.image_url,
                )
                for t in traces
            ],
            ai_summary=record.ai_summary,
        )
