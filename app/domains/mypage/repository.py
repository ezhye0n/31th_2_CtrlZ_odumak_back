from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.models import Member
from app.domains.book.models import Booklist
from app.domains.memo.models import Memo
from app.domains.mypage.models import ArchiveExport
from app.domains.room.models import Bookroom, BookroomMember


class MypageRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_member(self, member_id: int) -> Member | None:
        return await self.db.get(Member, member_id)

    async def archive_rooms(self, member_id: int):
        stmt = (
            select(BookroomMember, Bookroom, Booklist)
            .join(Bookroom, Bookroom.bookroom_id == BookroomMember.bookroom_id)
            .join(Booklist, Booklist.book_id == Bookroom.book_id)
            .where(
                BookroomMember.member_id == member_id,
                BookroomMember.member_status.in_(["active", "left"]),
                BookroomMember.status.in_(["completed", "paused"]) | (Bookroom.status == "CLOSED"),
            )
            .order_by(Bookroom.end_date.desc(), Bookroom.bookroom_id.desc())
        )
        return (await self.db.execute(stmt)).all()

    async def room_membership(self, room_id: int, member_id: int) -> BookroomMember | None:
        return await self.db.get(BookroomMember, (room_id, member_id))

    async def get_room(self, room_id: int) -> Bookroom | None:
        return await self.db.get(Bookroom, room_id)

    async def personal_memos(self, room_id: int, member_id: int) -> list[Memo]:
        stmt = (
            select(Memo)
            .where(
                Memo.bookroom_id == room_id,
                Memo.member_id == member_id,
                Memo.is_hidden.is_(False),
            )
            .order_by(Memo.created_at.asc(), Memo.memo_id.asc())
        )
        return list((await self.db.scalars(stmt)).all())

    async def save_export(self, export: ArchiveExport) -> None:
        self.db.add(export)
        await self.db.commit()
        await self.db.refresh(export)

    async def get_export(self, export_id: int, member_id: int) -> ArchiveExport | None:
        stmt = select(ArchiveExport).where(
            ArchiveExport.export_id == export_id, ArchiveExport.member_id == member_id
        )
        return (await self.db.scalars(stmt)).one_or_none()
