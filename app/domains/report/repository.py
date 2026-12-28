from sqlalchemy import and_, func, literal, select, text, union_all
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.comment.models import Comment
from app.domains.memo.models import Memo
from app.domains.report.models import Appeal, Report, ReportSubmission
from app.domains.room.models import Bookroom


class ReportRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, report_id: int) -> Report | None:
        return await self.db.get(Report, report_id)

    async def lock(self, report_id: int) -> Report | None:
        return await self.db.scalar(
            select(Report).where(Report.report_id == report_id).with_for_update()
        )

    @staticmethod
    def _targets():
        """신고 대상의 방, 작성자, 원문을 공통 형태로 조회한다."""
        memos = select(
            literal("memo").label("target_type"),
            Memo.memo_id.label("target_id"),
            Memo.bookroom_id.label("bookroom_id"),
            Memo.member_id.label("member_id"),
            Memo.content.label("content"),
        )
        comments = (
            select(
                literal("comment").label("target_type"),
                Comment.comment_id.label("target_id"),
                Memo.bookroom_id.label("bookroom_id"),
                Comment.member_id.label("member_id"),
                Comment.comment.label("content"),
            )
            .select_from(Comment)
            .join(Memo, Comment.memo_id == Memo.memo_id)
        )
        return union_all(memos, comments).subquery("report_targets")

    async def get_with_target(self, report_id: int):
        targets = self._targets()
        stmt = (
            select(
                Report,
                func.coalesce(Report.bookroom_id, targets.c.bookroom_id).label("bookroom_id"),
                targets.c.member_id,
                targets.c.content,
            )
            .outerjoin(
                targets,
                and_(
                    func.lower(Report.target_type) == targets.c.target_type,
                    Report.target_id == targets.c.target_id,
                ),
            )
            .where(Report.report_id == report_id)
        )
        return (await self.db.execute(stmt)).first()

    async def list_page(
        self,
        bookroom_id: int | None,
        status: str | None,
        target_type: str | None,
        page: int,
        size: int,
        owner_id: int | None = None,
    ):
        targets = self._targets()
        room_id = func.coalesce(Report.bookroom_id, targets.c.bookroom_id).label("bookroom_id")
        stmt = select(Report, room_id).outerjoin(
            targets,
            and_(
                func.lower(Report.target_type) == targets.c.target_type,
                Report.target_id == targets.c.target_id,
            ),
        )
        if bookroom_id is not None:
            stmt = stmt.where(room_id == bookroom_id)
        if owner_id is not None:
            stmt = stmt.where(
                room_id.in_(select(Bookroom.bookroom_id).where(Bookroom.owner_id == owner_id))
            )
        if status is not None:
            stmt = stmt.where(Report.status == status)
        if target_type is not None:
            stmt = stmt.where(func.lower(Report.target_type) == target_type)
        total = await self.db.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = await self.db.execute(
            stmt.order_by(Report.created_at.desc(), Report.report_id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        return list(rows.all()), total or 0

    async def submission_reporters(self, report_id: int) -> list[int]:
        stmt = select(ReportSubmission.reporter_id).where(
            ReportSubmission.report_id == report_id, ReportSubmission.reporter_id.is_not(None)
        )
        return list((await self.db.scalars(stmt)).all())

    async def list_by_target(self, target_type: str, target_id: int) -> list[Report]:
        stmt = (
            select(Report)
            .where(Report.target_type == target_type, Report.target_id == target_id)
            .order_by(Report.created_at.desc(), Report.report_id.desc())
        )
        return list((await self.db.scalars(stmt)).all())

    async def latest_appeal(self, report_id: int) -> Appeal | None:
        stmt = (
            select(Appeal)
            .where(Appeal.report_id == report_id)
            .order_by(Appeal.created_at.desc(), Appeal.appeal_id.desc())
            .limit(1)
        )
        return await self.db.scalar(stmt)

    async def get_or_create_locked(
        self,
        target_type: str,
        target_id: int,
        reporter_id: int,
        target_member_id: int,
        reason: str,
        bookroom_id: int,
    ) -> Report:
        """대상별 미처리 신고를 확보하고 집계가 끝날 때까지 잠근다."""
        stmt = (
            insert(Report)
            .values(
                target_type=target_type,
                target_id=target_id,
                reporter_id=reporter_id,
                target_member_id=target_member_id,
                bookroom_id=bookroom_id,
                reason=reason,
                status="PENDING",
            )
            .on_conflict_do_nothing(
                index_elements=[Report.target_type, Report.target_id],
                index_where=text("status <> 'RESOLVED'"),
            )
        )
        while True:
            await self.db.execute(stmt)
            report = await self.db.scalar(
                select(Report)
                .where(
                    Report.target_type == target_type,
                    Report.target_id == target_id,
                    Report.status != "RESOLVED",
                )
                .with_for_update()
            )
            if report is not None:
                return report
            # 충돌한 신고가 조회 전에 처리 완료되었다면 새 신고를 확보한다.

    async def add_submission(
        self,
        report_id: int,
        reporter_id: int,
        reason: str,
        detail: str | None,
    ) -> None:
        stmt = (
            insert(ReportSubmission)
            .values(report_id=report_id, reporter_id=reporter_id, reason=reason, detail=detail)
            .on_conflict_do_nothing(constraint="uq_report_submission_reporter")
        )
        await self.db.execute(stmt)

    async def count_submissions(self, report_id: int, reason: str | None = None) -> int:
        stmt = select(func.count(ReportSubmission.reporter_id)).where(
            ReportSubmission.report_id == report_id
        )
        if reason is not None:
            stmt = stmt.where(ReportSubmission.reason == reason)
        return (await self.db.scalar(stmt)) or 0

    def add(self, item: Report | Appeal | ReportSubmission) -> None:
        self.db.add(item)
