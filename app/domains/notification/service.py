from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.notification.models import Notification
from app.domains.notification.repository import NotificationRepository
from app.domains.notification.schemas import NotificationItem, NotificationListResponse


class NotificationService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = NotificationRepository(db)

    def create_notification(
        self,
        member_id: int,
        type: str,
        message: str,
        deeplink: str | None = None,
    ) -> Notification:
        """내부 로직: 새 메모/댓글/신고결과/마감임박/방설정변경 등에서 호출해 알림 적재.
        상위 서비스의 트랜잭션과 함께 묶이도록 commit()은 호출한 쪽에서 수행한다.
        """
        notification = Notification(
            member_id=member_id,
            type=type,
            message=message,
            deeplink=deeplink,
            is_read=False,
        )
        self.repo.add(notification)
        return notification

    async def get_my_notifications(self, member_id: int) -> NotificationListResponse:
        rows = await self.repo.list_by_member(member_id)
        return NotificationListResponse(
            notifications=[
                NotificationItem(
                    notification_id=n.notification_id,
                    type=n.type,
                    message=n.message,
                    deeplink=n.deeplink,
                    is_read=n.is_read,
                    created_at=n.created_at,
                )
                for n in rows
            ]
        )
