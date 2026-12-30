from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.deps import get_current_member_id
from app.common.response import ok
from app.core.database import get_db
from app.domains.record.schemas import RecordCreateResponse
from app.domains.record.service import RecordService

router = APIRouter(prefix="/archive", tags=["record"])


@router.post("/{room_id}/record")
async def create_record(
    room_id: int,
    response: Response,
    member_id: int = Depends(get_current_member_id),
    db: AsyncSession = Depends(get_db),
):
    # S-54-1(100번) 교환독서 기록 생성
    record_id, created = await RecordService(db).create_record(member_id=member_id, room_id=room_id)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return ok(RecordCreateResponse(record_id=record_id))


@router.get("/{room_id}/record")
async def get_record(
    room_id: int,
    member_id: int = Depends(get_current_member_id),
    db: AsyncSession = Depends(get_db),
):
    # S-54-2(101번) 교환독서 기록 조회
    data = await RecordService(db).get_record(member_id=member_id, room_id=room_id)
    return ok(data)
