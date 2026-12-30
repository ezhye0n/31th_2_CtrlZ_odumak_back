from datetime import datetime

from pydantic import BaseModel


class NotificationItem(BaseModel):
    notification_id: int
    type: str
    message: str
    deeplink: str | None = None
    is_read: bool
    created_at: datetime


class NotificationListResponse(BaseModel):
    notifications: list[NotificationItem]
