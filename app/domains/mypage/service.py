import asyncio

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.exceptions import AppException, NotFound, Unauthorized
from app.domains.mypage.models import ArchiveExport
from app.domains.mypage.render import render_export
from app.domains.mypage.repository import MypageRepository
from app.domains.mypage.schemas import (
    ArchiveRoom,
    ExportFormat,
    ExportResult,
    Profile,
    TimelineMemo,
)


class MypageService:
    def __init__(self, db: AsyncSession):
        self.repo = MypageRepository(db)

    async def profile(self, member_id: int) -> Profile:
        member = await self.repo.get_member(member_id)
        if member is None:
            raise Unauthorized()
        name = member.name if member.name and member.name.strip() else member.email.split("@")[0]
        return Profile(member_id=member.member_id, name=name, email=member.email)

    async def rooms(self, member_id: int) -> list[ArchiveRoom]:
        await self.profile(member_id)
        rows = await self.repo.archive_rooms(member_id)
        return [
            ArchiveRoom(
                room_id=room.bookroom_id,
                title=room.title,
                book_title=book.title,
                book_writer=book.writer,
                cover_image_url=book.cover_image_url,
                reading_status=membership.status,
                progress_rate=membership.progress_rate,
                room_status=room.status,
                end_date=room.end_date,
            )
            for membership, room, book in rows
        ]

    async def _room(self, room_id: int, member_id: int):
        await self.profile(member_id)
        room = await self.repo.get_room(room_id)
        if room is None:
            raise NotFound("ROOM_NOT_FOUND", "요청한 독서방을 찾을 수 없습니다.")
        membership = await self.repo.room_membership(room_id, member_id)
        if membership is None or membership.member_status not in ("active", "left"):
            raise NotFound("ROOM_NOT_FOUND", "요청한 독서방을 찾을 수 없습니다.")
        return room

    async def timeline(self, room_id: int, member_id: int) -> list[TimelineMemo]:
        await self._room(room_id, member_id)
        memos = await self.repo.personal_memos(room_id, member_id)
        return [
            TimelineMemo(
                memo_id=m.memo_id,
                chapter=m.chapter,
                page=m.page,
                quote=m.quote,
                content=m.content,
                created_at=m.created_at,
            )
            for m in memos
        ]

    async def create_export(
        self, room_id: int, member_id: int, format: ExportFormat
    ) -> ExportResult:
        room = await self._room(room_id, member_id)
        memos = await self.timeline(room_id, member_id)
        try:
            content = await asyncio.to_thread(render_export, room.title, memos, format)
        except Exception as exc:
            raise AppException(
                500, "EXPORT_FAILED", "파일 생성에 실패했습니다. 다시 시도해 주세요."
            ) from exc
        export = ArchiveExport(
            member_id=member_id, bookroom_id=room_id, format=format, content=content
        )
        try:
            await self.repo.save_export(export)
        except SQLAlchemyError as exc:
            raise AppException(
                500, "EXPORT_FAILED", "파일 저장에 실패했습니다. 다시 시도해 주세요."
            ) from exc
        return ExportResult(export_id=export.export_id)

    async def export(self, export_id: int, member_id: int) -> ArchiveExport:
        await self.profile(member_id)
        export = await self.repo.get_export(export_id, member_id)
        if export is None:
            raise NotFound("EXPORT_NOT_FOUND", "요청한 내보내기 파일을 찾을 수 없습니다.")
        return export
