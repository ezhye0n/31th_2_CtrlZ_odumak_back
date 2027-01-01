from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.domains.comment.service import CommentService
from app.domains.report.repository import ReportRepository
from app.domains.report.schemas import ReportCreate
from app.domains.report.service import ReportService
from app.domains.room.service import RoomService


def make_service():
    db = SimpleNamespace(get=AsyncMock(), commit=AsyncMock(), rollback=AsyncMock())
    service = ReportService(db)
    service.repo = SimpleNamespace(
        get_or_create_locked=AsyncMock(),
        add_submission=AsyncMock(),
        count_submissions=AsyncMock(),
    )
    service._record_review_result = AsyncMock()
    return service, db


async def test_spoiler_threshold_hides_and_marks_memo(monkeypatch):
    service, db = make_service()
    memo = SimpleNamespace(member_id=4, bookroom_id=3, is_hidden=False)
    report = SimpleNamespace(report_id=12, status="PENDING", auto_hidden_memo=False)
    monkeypatch.setattr(CommentService, "_get_accessible_memo", AsyncMock(return_value=memo))
    service.repo.get_or_create_locked.return_value = report
    service.repo.count_submissions.side_effect = [3, 3]
    result = await service.create(
        2, ReportCreate(target_type="memo", target_id=5, reason="SPOILER")
    )
    assert result is report
    assert report.status == "ESCALATED" and report.auto_hidden_memo and memo.is_hidden
    db.commit.assert_awaited_once()


async def test_reject_restores_only_automatically_hidden_memo():
    service, db = make_service()
    memo = SimpleNamespace(is_hidden=True)
    db.get.return_value = memo
    report = SimpleNamespace(
        target_type="memo", target_id=5, status="ESCALATED", auto_hidden_memo=True
    )
    await service._apply_review(report, 3, "REJECT")
    assert not memo.is_hidden and not report.auto_hidden_memo
    service._record_review_result.assert_awaited_once_with(report, "REJECT")

    memo.is_hidden = True
    report.auto_hidden_memo = False
    await service._apply_review(report, 3, "REJECT")
    assert memo.is_hidden


async def test_report_kick_keeps_membership_and_offers_next_seat(monkeypatch):
    service, db = make_service()
    membership = SimpleNamespace(member_status="active", offer_expires_at=123)
    db.get.side_effect = [SimpleNamespace(owner_id=7), membership]
    offer = AsyncMock()
    monkeypatch.setattr(RoomService, "offer_next_waiting", offer)
    report = SimpleNamespace(status="PENDING", target_member_id=4)
    await service._apply_review(report, 3, "KICK")
    assert membership.member_status == "kicked" and membership.offer_expires_at is None
    db.commit.assert_awaited_once()
    offer.assert_awaited_once_with(3)


async def test_only_unresolved_reports_are_reused():
    from sqlalchemy.dialects import postgresql

    report = SimpleNamespace(report_id=13, status="PENDING")
    db = SimpleNamespace(execute=AsyncMock(), scalar=AsyncMock(return_value=report))
    result = await ReportRepository(db).get_or_create_locked("memo", 5, 2, 4, "ABUSE", 3)
    assert result is report
    insert_stmt = db.execute.await_args.args[0]
    select_stmt = db.scalar.await_args.args[0]
    insert_sql = str(insert_stmt.compile(dialect=postgresql.dialect()))
    select_params = select_stmt.compile(dialect=postgresql.dialect()).params
    assert "WHERE status <> 'RESOLVED'" in insert_sql
    assert "RESOLVED" in select_params.values()


async def test_report_against_owner_escalates_immediately(monkeypatch):
    service, db = make_service()
    memo = SimpleNamespace(member_id=7, bookroom_id=3, is_hidden=False)
    report = SimpleNamespace(report_id=14, status="PENDING", auto_hidden_memo=False)
    monkeypatch.setattr(CommentService, "_get_accessible_memo", AsyncMock(return_value=memo))
    service.repo.get_or_create_locked.return_value = report
    service.repo.count_submissions.return_value = 1
    db.get.return_value = SimpleNamespace(owner_id=7)

    result = await service.create(2, ReportCreate(target_type="memo", target_id=5, reason="ABUSE"))
    assert result is report
    assert report.status == "ESCALATED"
    assert not report.auto_hidden_memo and not memo.is_hidden
    db.commit.assert_awaited_once()
