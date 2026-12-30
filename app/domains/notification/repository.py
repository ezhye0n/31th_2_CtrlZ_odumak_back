from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.notification.models import Notification


class NotificationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    def add(self, notification: Notification) -> None:
        self.db.add(notification)

    async def list_by_member(self, member_id: int) -> list[Notification]:
        stmt = (
            select(Notification)
            .where(Notification.member_id == member_id)
            .order_by(Notification.created_at.desc())
        )
        return list((await self.db.scalars(stmt)).all())
