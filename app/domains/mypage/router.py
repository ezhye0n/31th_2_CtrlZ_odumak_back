from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.deps import get_current_member_id
from app.common.response import ApiResponse, ok
from app.core.database import get_db
from app.domains.mypage.schemas import (
    ArchiveRoomsResponse,
    DownloadResult,
    ExportRequest,
    ExportResult,
    MypageErrorResponse,
    ProfileResponse,
    TimelineResponse,
)
from app.domains.mypage.service import MypageService

router = APIRouter(tags=["마이페이지·아카이브"])


def error_responses(*codes: int) -> dict:
    descriptions = {
        400: "잘못된 요청",
        401: "인증 필요",
        404: "대상 없음",
        500: "파일 생성 실패",
    }
    return {
        code: {"model": MypageErrorResponse, "description": descriptions[code]} for code in codes
    }


def get_service(db: AsyncSession = Depends(get_db)) -> MypageService:
    return MypageService(db)


@router.get(
    "/users/me",
    response_model=ApiResponse[ProfileResponse],
    responses=error_responses(401),
)
async def get_profile(
    member_id: int = Depends(get_current_member_id), service: MypageService = Depends(get_service)
):
    """마이페이지 진입점 (91)"""
    return ok({"profile": await service.profile(member_id)})


@router.get(
    "/users/me/archive",
    response_model=ApiResponse[ArchiveRoomsResponse],
    responses=error_responses(401),
)
async def get_archive_rooms(
    member_id: int = Depends(get_current_member_id), service: MypageService = Depends(get_service)
):
    """완독·종료 방 목록 조회 (92)"""
    return ok({"rooms": await service.rooms(member_id)})


@router.get(
    "/archive/{room_id}/timeline",
    response_model=ApiResponse[TimelineResponse],
    responses=error_responses(400, 401, 404),
)
async def get_timeline(
    room_id: int,
    member_id: int = Depends(get_current_member_id),
    service: MypageService = Depends(get_service),
):
    """내 메모 타임라인 열람 (93)"""
    return ok({"memos": await service.timeline(room_id, member_id)})


@router.post(
    "/archive/{room_id}/export",
    status_code=201,
    response_model=ApiResponse[ExportResult],
    responses=error_responses(400, 401, 404, 500),
)
async def create_export(
    room_id: int,
    body: ExportRequest,
    member_id: int = Depends(get_current_member_id),
    service: MypageService = Depends(get_service),
):
    """아카이브 포맷 선택 및 생성 (94)"""
    return ok(await service.create_export(room_id, member_id, body.format))


@router.get(
    "/archive/exports/{export_id}",
    response_model=ApiResponse[DownloadResult],
    responses=error_responses(400, 401, 404),
)
async def get_export(
    export_id: int,
    request: Request,
    member_id: int = Depends(get_current_member_id),
    service: MypageService = Depends(get_service),
):
    """아카이브 다운로드·공유 URL 조회 (95)"""
    await service.export(export_id, member_id)
    url = str(request.url_for("download_archive_export", export_id=export_id))
    return ok(DownloadResult(download_url=url))


@router.get(
    "/archive/exports/{export_id}/file",
    name="download_archive_export",
    responses={
        **error_responses(400, 401, 404),
        200: {
            "description": "생성된 아카이브 파일",
            "content": {
                "application/pdf": {"schema": {"type": "string", "format": "binary"}},
                "image/svg+xml": {"schema": {"type": "string", "format": "binary"}},
                "text/plain": {"schema": {"type": "string", "format": "binary"}},
            },
        },
    },
)
async def download_export(
    export_id: int,
    member_id: int = Depends(get_current_member_id),
    service: MypageService = Depends(get_service),
):
    """실제 아카이브 파일 내려받는 보조 API (113)"""
    export = await service.export(export_id, member_id)
    extension, media_type = {
        "pdf": ("pdf", "application/pdf"),
        "image": ("svg", "image/svg+xml"),
        "text": ("txt", "text/plain"),
    }[export.format]
    return Response(
        content=export.content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="archive-{export_id}.{extension}"'},
    )
