from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.deps import get_current_member_id
from app.common.response import ok
from app.core.database import get_db
from app.domains.notification.service import NotificationService

router = APIRouter(prefix="/notifications", tags=["notification"])


@router.get("")
async def get_notifications(
    member_id: int = Depends(get_current_member_id),
    db: AsyncSession = Depends(get_db),
):
    # S-51-2(89번) 알림 열람 및 딥링크
    data = await NotificationService(db).get_my_notifications(member_id=member_id)
    return ok(data)
