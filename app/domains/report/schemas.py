from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

TargetType = Literal["memo", "comment"]
ReportReason = Literal["SPOILER", "ABUSE", "SPAM", "OTHER"]
ActionType = Literal["REJECT", "WARN", "DELETE", "KICK"]
ReportStatus = Literal["PENDING", "ESCALATED", "RESOLVED"]
AppealStatus = Literal["PENDING", "APPROVED", "REJECTED"]
AppealReason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ReportCreate(BaseModel):
    target_type: TargetType
    target_id: int = Field(gt=0)
    reason: ReportReason
    detail: str | None = None

    @model_validator(mode="after")
    def check_spoiler_target(self):
        if self.reason == "SPOILER" and self.target_type != "memo":
            raise ValueError("스포일러 신고는 메모에만 사용할 수 있습니다.")
        return self


class ReportCreateResponse(BaseModel):
    report_id: int


class AppealCreateResponse(BaseModel):
    appeal_id: int


class ReportError(BaseModel):
    code: str
    message: str


class ReportErrorResponse(BaseModel):
    success: Literal[False] = False
    data: None = None
    error: ReportError


class ReportReview(BaseModel):
    action_type: ActionType


class AppealCreate(BaseModel):
    reason: AppealReason


class ReportItem(BaseModel):
    report_id: int
    bookroom_id: int
    target_type: TargetType
    target_id: int
    reason: ReportReason
    status: ReportStatus
    action_type: ActionType | None
    created_at: datetime


class ReportList(BaseModel):
    items: list[ReportItem]
    total_count: int
    page: int
    size: int


class ReportMember(BaseModel):
    member_id: int
    name: str


class AppealItem(BaseModel):
    appeal_id: int
    reason: str
    status: AppealStatus
    created_at: datetime


class ReportDetail(ReportItem):
    reporter: ReportMember | None
    target_member: ReportMember | None
    target_content: str | None
    appeal: AppealItem | None
