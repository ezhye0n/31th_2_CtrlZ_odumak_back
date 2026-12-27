from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

# 입력 원문은 공백 포함 120자, 공백 제외 100자 이하로 제한한다.
CommentContent = Annotated[str, StringConstraints(min_length=1)]
ReportReason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]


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
    reason: ReportReason


class CommentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    comment_id: int
    member_id: int
    memo_id: int
    name: str | None
    comment: str
    created_at: datetime
