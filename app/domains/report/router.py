from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.deps import get_current_member_id
from app.common.response import ApiResponse, ok
from app.core.database import get_db
from app.domains.report.schemas import (
    AppealCreate,
    AppealCreateResponse,
    ReportCreate,
    ReportCreateResponse,
    ReportDetail,
    ReportErrorResponse,
    ReportList,
    ReportReview,
    ReportStatus,
    TargetType,
)
from app.domains.report.service import ReportService

router = APIRouter(tags=["신고·제재"])


def error_responses(*codes: int) -> dict:
    descriptions = {
        400: "잘못된 요청",
        401: "인증 필요",
        403: "권한 없음",
        404: "대상 없음",
        409: "이미 처리된 요청",
    }
    return {
        code: {"model": ReportErrorResponse, "description": descriptions[code]} for code in codes
    }


def get_service(db: AsyncSession = Depends(get_db)) -> ReportService:
    return ReportService(db)


@router.post(
    "/reports",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[ReportCreateResponse],
    responses=error_responses(400, 401, 403, 404),
)
async def create_report(
    body: ReportCreate,
    member_id: int = Depends(get_current_member_id),
    service: ReportService = Depends(get_service),
):
    """S-25-1 신고 제출 (79)"""
    report = await service.create(member_id, body)
    return ok({"report_id": report.report_id})


@router.get(
    "/reports", response_model=ApiResponse[ReportList], responses=error_responses(400, 401, 403)
)
async def list_reports(
    bookroom_id: int | None = Query(default=None, ge=1),
    status: ReportStatus | None = Query(default=None),
    target_type: TargetType | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    member_id: int = Depends(get_current_member_id),
    service: ReportService = Depends(get_service),
):
    """S-45-4 신고 목록 조회 (110)"""
    result = await service.list_reports(member_id, bookroom_id, status, target_type, page, size)
    return ok(result)


@router.get(
    "/reports/{report_id}",
    response_model=ApiResponse[ReportDetail],
    responses=error_responses(400, 401, 403, 404),
)
async def get_report(
    report_id: int,
    member_id: int = Depends(get_current_member_id),
    service: ReportService = Depends(get_service),
):
    """S-45-5 신고 상세 조회 (111)"""
    result = await service.get_detail(member_id, report_id)
    return ok(result)


@router.patch(
    "/reports/{report_id}/room-review",
    response_model=ApiResponse[None],
    responses=error_responses(400, 401, 403, 404, 409),
)
async def review_room_report(
    report_id: int,
    body: ReportReview,
    member_id: int = Depends(get_current_member_id),
    service: ReportService = Depends(get_service),
):
    """S-45-1 방장 검토 (81)"""
    await service.room_review(member_id, report_id, body)
    return ok()


@router.patch(
    "/reports/{report_id}/admin-review",
    response_model=ApiResponse[None],
    responses=error_responses(400, 401, 403, 404, 409),
)
async def review_admin_report(
    report_id: int,
    body: ReportReview,
    member_id: int = Depends(get_current_member_id),
    service: ReportService = Depends(get_service),
):
    """S-45-2 운영자 검토 (82)"""
    await service.admin_review(member_id, report_id, body)
    return ok()


@router.post(
    "/reports/{report_id}/appeal",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[AppealCreateResponse],
    responses=error_responses(400, 401, 403, 404, 409),
)
async def create_appeal(
    report_id: int,
    body: AppealCreate,
    member_id: int = Depends(get_current_member_id),
    service: ReportService = Depends(get_service),
):
    """S-47-3 이의제기 (87)"""
    appeal = await service.create_appeal(member_id, report_id, body)
    return ok({"appeal_id": appeal.appeal_id})
