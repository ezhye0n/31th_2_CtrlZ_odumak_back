from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.common.exceptions import BadRequest, Conflict, Forbidden, NotFound
from app.domains.report.schemas import AppealCreate, ReportReview
from app.domains.report.service import ReportService


def make_service():
    db = SimpleNamespace(
        get=AsyncMock(),
        scalar=AsyncMock(),
        commit=AsyncMock(),
        rollback=AsyncMock(),
        flush=AsyncMock(),
        add=lambda _: None,
    )
    service = ReportService(db)
    service.repo = SimpleNamespace(
        lock=AsyncMock(),
        get_with_target=AsyncMock(),
        submission_reporters=AsyncMock(return_value=[]),
        latest_appeal=AsyncMock(),
        add=lambda _: None,
        list_page=AsyncMock(return_value=([], 0)),
    )
    return service, db


def make_row(**overrides):
    fields = dict(
        report_id=1,
        target_member_id=4,
        reporter_id=2,
        status="PENDING",
        action_type=None,
        reason="SPOILER",
    )
    report = SimpleNamespace(**(fields | overrides))

    class Row:
        bookroom_id = 3

        def __getitem__(self, index):
            return report if index == 0 else None

        def __iter__(self):
            return iter((report, self.bookroom_id, report.target_member_id, "내용"))

    return report, Row()


@pytest.mark.asyncio
async def test_room_review_resolves_and_notifies():
    service, db = make_service()
    report, row = make_row()
    service.repo.lock.return_value = report
    service.repo.get_with_target.return_value = row
    db.get.return_value = SimpleNamespace(owner_id=7)
    await service.room_review(7, 1, ReportReview(action_type="WARN"))
    assert report.status == "RESOLVED" and report.action_type == "WARN"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_escalated_report_requires_admin_review():
    service, db = make_service()
    report, row = make_row(status="ESCALATED")
    service.repo.lock.return_value = report
    service.repo.get_with_target.return_value = row
    db.get.return_value = SimpleNamespace(owner_id=7)
    with pytest.raises(Forbidden):
        await service.room_review(7, 1, ReportReview(action_type="REJECT"))
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_report_and_repeat_review():
    service, db = make_service()
    service.repo.lock.return_value = None
    with pytest.raises(NotFound):
        await service._locked_review_row(1)
    report, _ = make_row(status="RESOLVED")
    with pytest.raises(Conflict):
        await service._apply_review(report, 3, "REJECT")
    db.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_appeal_requires_completed_sanction():
    service, db = make_service()
    report, row = make_row()
    service.repo.lock.return_value = report
    service.repo.get_with_target.return_value = row
    with pytest.raises(BadRequest):
        await service.create_appeal(4, 1, AppealCreate(reason="재검토"))
    with pytest.raises(Forbidden):
        await service.create_appeal(5, 1, AppealCreate(reason="재검토"))
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_detail_hides_reporter_from_target():
    service, db = make_service()
    report, row = make_row(
        target_type="memo",
        target_id=5,
        target_member_id=4,
        reporter_id=2,
        created_at="2026-01-01T00:00:00Z",
    )
    service.repo.get_with_target.return_value = row
    service.repo.latest_appeal.return_value = None
    db.get.side_effect = lambda model, pk: {
        4: SimpleNamespace(member_id=4, name="피신고자", role="user"),
        2: SimpleNamespace(member_id=2, name="신고자", role="user"),
        3: SimpleNamespace(owner_id=7),
    }.get(pk)

    detail = await service.get_detail(4, 1)
    assert detail.reporter is None
    assert detail.target_member is not None and detail.target_member.member_id == 4


@pytest.mark.asyncio
async def test_get_detail_shows_reporter_to_admin():
    service, db = make_service()
    report, row = make_row(
        target_type="memo",
        target_id=5,
        target_member_id=4,
        reporter_id=2,
        created_at="2026-01-01T00:00:00Z",
    )
    service.repo.get_with_target.return_value = row
    service.repo.latest_appeal.return_value = None
    db.get.side_effect = lambda model, pk: {
        1: SimpleNamespace(member_id=1, name="운영자", role="admin"),
        4: SimpleNamespace(member_id=4, name="피신고자", role="user"),
        2: SimpleNamespace(member_id=2, name="신고자", role="user"),
        3: SimpleNamespace(owner_id=7),
    }.get(pk)

    detail = await service.get_detail(1, 1)
    assert detail.reporter is not None and detail.reporter.member_id == 2


@pytest.mark.asyncio
async def test_owner_cannot_review_report_against_self():
    service, db = make_service()
    report, row = make_row(target_member_id=7, status="PENDING")
    service.repo.lock.return_value = report
    service.repo.get_with_target.return_value = row
    db.get.return_value = SimpleNamespace(owner_id=7)

    with pytest.raises(Forbidden) as exc:
        await service.room_review(7, 1, ReportReview(action_type="REJECT"))
    assert exc.value.code == "ADMIN_REVIEW_REQUIRED"
    db.commit.assert_not_awaited()
