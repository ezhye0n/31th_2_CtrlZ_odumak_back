from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.domains.report.schemas import (
    AppealCreate,
    AppealItem,
    ReportCreate,
    ReportItem,
    ReportReview,
)


@pytest.mark.parametrize("reason", ["SPOILER", "ABUSE", "SPAM", "OTHER"])
def test_report_reason_choices(reason):
    report = ReportCreate(target_type="memo", target_id=1, reason=reason)
    assert report.reason == reason


def test_report_rejects_unknown_reason_and_comment_spoiler():
    for target_type, reason in [("memo", "UNKNOWN"), ("comment", "SPOILER")]:
        with pytest.raises(ValidationError):
            ReportCreate(target_type=target_type, target_id=1, reason=reason)


@pytest.mark.parametrize("action", ["REJECT", "WARN", "DELETE", "KICK"])
def test_review_action_choices(action):
    assert ReportReview(action_type=action).action_type == action


def test_appeal_reason_is_free_text():
    reason = "조치 내용을 다시 검토해 주세요."
    assert AppealCreate(reason=reason).reason == reason


def test_response_status_choices():
    now = datetime.now(UTC)
    report = dict(
        report_id=1,
        bookroom_id=1,
        target_type="memo",
        target_id=1,
        reason="SPOILER",
        status="PENDING",
        action_type=None,
        created_at=now,
    )
    appeal = dict(appeal_id=1, reason="재검토 요청", status="PENDING", created_at=now)
    for status in ("PENDING", "ESCALATED", "RESOLVED"):
        ReportItem(**{**report, "status": status})
    for status in ("PENDING", "APPROVED", "REJECTED"):
        AppealItem(**{**appeal, "status": status})
    with pytest.raises(ValidationError):
        ReportItem(**{**report, "status": "UNKNOWN"})
    with pytest.raises(ValidationError):
        AppealItem(**{**appeal, "status": "UNKNOWN"})
