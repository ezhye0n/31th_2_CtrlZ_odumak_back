from datetime import datetime
from typing import Literal

from pydantic import BaseModel

ExportFormat = Literal["pdf", "image", "text"]


class Profile(BaseModel):
    member_id: int
    name: str
    email: str


class ArchiveRoom(BaseModel):
    room_id: int
    title: str
    book_title: str
    book_writer: str
    cover_image_url: str | None
    reading_status: str
    progress_rate: float
    room_status: str
    end_date: datetime


class TimelineMemo(BaseModel):
    memo_id: int
    chapter: int
    page: int | None
    quote: str | None
    content: str
    created_at: datetime


class ProfileResponse(BaseModel):
    profile: Profile


class ArchiveRoomsResponse(BaseModel):
    rooms: list[ArchiveRoom]


class TimelineResponse(BaseModel):
    memos: list[TimelineMemo]


class ExportRequest(BaseModel):
    format: ExportFormat


class ExportResult(BaseModel):
    export_id: int


class DownloadResult(BaseModel):
    download_url: str


class MypageError(BaseModel):
    code: str
    message: str


class MypageErrorResponse(BaseModel):
    success: Literal[False] = False
    data: None = None
    error: MypageError
