from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.memo.models import Memo  # 실제 메모 모델/컬럼명에 맞게 확인
from app.domains.record.models import Bookrecord, BookrecordTrace
from app.domains.room.models import Bookroom, BookroomMember


class RecordRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_room(self, room_id: int) -> Bookroom | None:
        return await self.db.get(Bookroom, room_id)

    async def get_room_member(self, room_id: int, member_id: int) -> BookroomMember | None:
        stmt = select(BookroomMember).where(
            BookroomMember.bookroom_id == room_id,
            BookroomMember.member_id == member_id,
        )
        return await self.db.scalar(stmt)

    async def get_by_room_id(self, room_id: int) -> Bookrecord | None:
        stmt = select(Bookrecord).where(Bookrecord.bookroom_id == room_id)
        return await self.db.scalar(stmt)

    def add(self, instance: Bookrecord | BookrecordTrace) -> None:
        self.db.add(instance)

    async def get_top_chapter_by_memos(self, room_id: int) -> tuple[int, int]:
        stmt = (
            select(Memo.chapter, func.count(Memo.memo_id).label("cnt"))
            .where(Memo.bookroom_id == room_id)
            .group_by(Memo.chapter)
            .order_by(func.count(Memo.memo_id).desc())
            .limit(1)
        )
        row = (await self.db.execute(stmt)).first()
        if row is None:
            return 0, 0
        return row[0], row[1]

    async def list_member_memos(self, room_id: int, member_id: int) -> list[Memo]:
        stmt = (
            select(Memo)
            .where(Memo.bookroom_id == room_id, Memo.member_id == member_id)
            .order_by(Memo.created_at.asc())
        )
        return list((await self.db.scalars(stmt)).all())

    async def list_traces_by_member(self, record_id: int, member_id: int) -> list[BookrecordTrace]:
        stmt = (
            select(BookrecordTrace)
            .where(
                BookrecordTrace.record_id == record_id,
                BookrecordTrace.member_id == member_id,
            )
            .order_by(BookrecordTrace.created_at.asc())
        )
        return list((await self.db.scalars(stmt)).all())
