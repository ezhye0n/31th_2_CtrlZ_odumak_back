from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

# 입력 원문은 공백 포함 120자, 공백 제외 100자 이하로 제한한다.
CommentContent = Annotated[str, StringConstraints(min_length=1)]


def _validate_content_length(v: str) -> str:
    if len(v) > 120:
        raise ValueError("공백 포함 120자 이하로 입력해 주세요.")
    length_without_spaces = len("".join(v.split()))
    if length_without_spaces == 0:
        raise ValueError("내용을 입력해 주세요.")
    if length_without_spaces > 100:
        raise ValueError("공백 제외 100자 이하로 입력해 주세요.")
    return v.strip()


class CommentCreate(BaseModel):
    content: CommentContent

    @field_validator("content")
    @classmethod
    def check_len(cls, v: str) -> str:
        return _validate_content_length(v)


class CommentUpdate(BaseModel):
    content: CommentContent

    @field_validator("content")
    @classmethod
    def check_len(cls, v: str) -> str:
        return _validate_content_length(v)


class CommentReportCreate(BaseModel):
    reason: Literal["ABUSE", "SPAM", "OTHER"]
    detail: str | None = None


class CommentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    comment_id: int
    member_id: int
    memo_id: int
    name: str | None
    comment: str
    created_at: datetime


class CommentListResponse(BaseModel):
    comments: list[CommentItem]


class CommentIdResponse(BaseModel):
    comment_id: int


class CommentDeleteResponse(BaseModel):
    deleted_type: Literal["placeholder", "hard"]


class CommentReportResponse(BaseModel):
    report_id: int


class CommentError(BaseModel):
    code: str
    message: str


class CommentErrorResponse(BaseModel):
    success: Literal[False] = False
    data: None = None
    error: CommentError
