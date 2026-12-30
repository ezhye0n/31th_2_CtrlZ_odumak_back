from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.exceptions import BadRequest, Conflict, Forbidden, NotFound
from app.domains.auth.models import Member
from app.domains.notification.models import Notification
from app.domains.report.models import Appeal, Report
from app.domains.report.repository import ReportRepository
from app.domains.report.schemas import (
    AppealItem,
    ReportCreate,
    ReportDetail,
    ReportItem,
    ReportList,
    ReportMember,
)
from app.domains.room.models import Bookroom, BookroomMember

ESCALATION_THRESHOLD = 3
SPOILER_THRESHOLD = 3


class ReportService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = ReportRepository(db)

    async def _review_row(self, report_id: int):
        row = await self.repo.get_with_target(report_id)
        if row is None or row.bookroom_id is None:
            raise NotFound("REPORT_NOT_FOUND", "요청한 신고 내역을 찾을 수 없습니다.")
        return row

    async def _locked_review_row(self, report_id: int):
        if await self.repo.lock(report_id) is None:
            raise NotFound("REPORT_NOT_FOUND", "요청한 신고 내역을 찾을 수 없습니다.")
        return await self._review_row(report_id)

    async def _is_admin(self, member_id: int) -> bool:
        member = await self.db.get(Member, member_id)
        return member is not None and member.role == "admin"

    async def _is_owner(self, member_id: int, room_id: int) -> bool:
        room = await self.db.get(Bookroom, room_id)
        return room is not None and room.owner_id == member_id

    async def list_reports(self, member_id, bookroom_id, status, target_type, page, size):
        admin = await self._is_admin(member_id)
        if (
            not admin
            and bookroom_id is not None
            and not await self._is_owner(member_id, bookroom_id)
        ):
            raise Forbidden("FORBIDDEN", "신고 목록을 조회할 권한이 없습니다.")
        if not admin and bookroom_id is None:
            rooms = await self.db.scalar(
                select(Bookroom.bookroom_id).where(Bookroom.owner_id == member_id).limit(1)
            )
            if rooms is None:
                raise Forbidden("FORBIDDEN", "신고 목록을 조회할 권한이 없습니다.")
        return await self._list_page_data(
            bookroom_id, status, target_type, page, size, None if admin else member_id
        )

    async def get_detail(self, member_id: int, report_id: int):
        row = await self._review_row(report_id)
        report = row[0]
        is_admin = await self._is_admin(member_id)
        is_owner = await self._is_owner(member_id, row.bookroom_id)
        is_target = report.target_member_id == member_id
        is_reporter = member_id in await self.repo.submission_reporters(report_id)
        if not (is_admin or is_owner or is_target or is_reporter):
            raise Forbidden("FORBIDDEN", "해당 신고 내역을 조회할 권한이 없습니다.")
        hide_reporter = is_target and not is_admin
        return await self._detail_data(report_id, hide_reporter=hide_reporter)

    async def room_review(self, member_id: int, report_id: int, body):
        row = await self._locked_review_row(report_id)
        report = row[0]
        if not await self._is_owner(member_id, row.bookroom_id):
            raise Forbidden("ROOM_OWNER_ONLY", "방장만 수행할 수 있는 작업입니다.")
        if report.status == "ESCALATED" or report.target_member_id == member_id:
            raise Forbidden("ADMIN_REVIEW_REQUIRED", "운영자 검토가 필요한 신고입니다.")
        await self._apply_review(report, row.bookroom_id, body.action_type)

    async def admin_review(self, member_id: int, report_id: int, body):
        if not await self._is_admin(member_id):
            raise Forbidden("FORBIDDEN", "운영자만 수행할 수 있는 작업입니다.")
        row = await self._locked_review_row(report_id)
        await self._apply_review(row[0], row.bookroom_id, body.action_type)

    async def _apply_review(self, report: Report, room_id: int, action_type: str):
        from app.domains.comment.models import Comment
        from app.domains.memo.models import Memo

        try:
            if report.status == "RESOLVED":
                raise Conflict("REPORT_ALREADY_RESOLVED", "이미 처리된 신고입니다.")
            if action_type == "REJECT" and report.auto_hidden_memo:
                memo = await self.db.get(Memo, report.target_id)
                if memo is not None:
                    memo.is_hidden = False
                report.auto_hidden_memo = False
            if action_type == "DELETE":
                if report.target_type.lower() == "memo":
                    from app.domains.memo.service import MemoService

                    target = await self.db.get(Memo, report.target_id)
                    if target is not None:
                        cluster_id = target.cluster_id
                        await self.db.delete(target)
                        await self.db.flush()
                        await MemoService(self.db).matcher.cleanup(cluster_id)
                else:
                    target = await self.db.get(Comment, report.target_id)
                    if target is not None:
                        target.is_deleted = True
                        target.comment = "삭제된 댓글입니다."
            elif action_type == "KICK":
                if report.target_member_id is None:
                    raise BadRequest("INVALID_INPUT", "피신고자를 찾을 수 없습니다.")
                room = await self.db.get(Bookroom, room_id)
                if room is not None and room.owner_id == report.target_member_id:
                    raise BadRequest("CANNOT_KICK_OWNER", "방장은 강퇴할 수 없습니다.")
                membership = await self.db.get(BookroomMember, (room_id, report.target_member_id))
                if membership is not None:
                    membership.member_status = "kicked"
                    membership.offer_expires_at = None
                else:
                    from datetime import UTC, datetime

                    self.db.add(
                        BookroomMember(
                            bookroom_id=room_id,
                            member_id=report.target_member_id,
                            member_status="kicked",
                            joined_at=datetime.now(UTC),
                        )
                    )
            await self._record_review_result(report, action_type)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise

        if action_type == "KICK":
            from app.domains.room.service import RoomService

            await RoomService(self.db).offer_next_waiting(room_id)

    async def create_appeal(self, member_id: int, report_id: int, body):
        row = await self._locked_review_row(report_id)
        report = row[0]
        if report.target_member_id != member_id:
            raise Forbidden("FORBIDDEN", "피신고자만 이의를 제기할 수 있습니다.")
        if report.status != "RESOLVED" or report.action_type in (None, "REJECT"):
            raise BadRequest("INVALID_INPUT", "제재가 완료된 신고에만 이의를 제기할 수 있습니다.")
        if await self.repo.latest_appeal(report_id) is not None:
            raise Conflict("APPEAL_ALREADY_EXISTS", "이미 이의를 제기한 신고입니다.")
        try:
            appeal = await self._store_appeal(report_id, body.reason)
            await self.db.commit()
            return appeal
        except Exception:
            await self.db.rollback()
            raise

    async def create(self, member_id: int, body: ReportCreate) -> Report:
        # 기존 댓글 도메인의 대상 조회 흐름을 재사용한다.
        from app.domains.comment.service import CommentService

        comments = CommentService(self.db)
        if body.target_type == "memo":
            memo = await comments._get_accessible_memo(member_id, body.target_id)
            target_member_id = memo.member_id
        else:
            comment = await comments._get_comment_or_404(body.target_id)
            memo = await comments._get_accessible_memo(member_id, comment.memo_id)
            target_member_id = comment.member_id

        if target_member_id == member_id:
            raise Forbidden("CANNOT_REPORT_OWN", "본인이 작성한 항목은 신고할 수 없습니다.")

        try:
            report = await self.repo.get_or_create_locked(
                body.target_type,
                body.target_id,
                member_id,
                target_member_id,
                body.reason,
                memo.bookroom_id,
            )
            await self.repo.add_submission(report.report_id, member_id, body.reason, body.detail)
            count = await self.repo.count_submissions(report.report_id)
            is_target_owner = await self._is_owner(target_member_id, memo.bookroom_id)
            if report.status == "PENDING" and (count >= ESCALATION_THRESHOLD or is_target_owner):
                report.status = "ESCALATED"
            if body.target_type == "memo" and report.status == "ESCALATED":
                spoiler_count = await self.repo.count_submissions(report.report_id, "SPOILER")
                if spoiler_count >= SPOILER_THRESHOLD and not memo.is_hidden:
                    memo.is_hidden = True
                    report.auto_hidden_memo = True
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        return report

    async def _list_page_data(
        self,
        bookroom_id: int | None,
        status: str | None,
        target_type: str | None,
        page: int,
        size: int,
        owner_id: int | None = None,
    ) -> ReportList:
        rows, total = await self.repo.list_page(
            bookroom_id, status, target_type, page, size, owner_id
        )
        return ReportList(
            items=[self._report_item(report, room_id) for report, room_id in rows],
            total_count=total,
            page=page,
            size=size,
        )

    async def _member_item(self, member_id: int | None) -> ReportMember | None:
        if member_id is None:
            return None
        member = await self.db.get(Member, member_id)
        return ReportMember(member_id=member.member_id, name=member.name) if member else None

    async def _detail_data(
        self, report_id: int, *, hide_reporter: bool = False
    ) -> ReportDetail | None:
        row = await self.repo.get_with_target(report_id)
        if row is None or row.bookroom_id is None:
            return None
        report, room_id, _, content = row
        return self._report_detail(
            report,
            room_id,
            None if hide_reporter else await self._member_item(report.reporter_id),
            await self._member_item(report.target_member_id),
            content,
            await self.repo.latest_appeal(report_id),
        )

    async def _store_appeal(self, report_id: int, reason: str) -> Appeal:
        """이의제기 접수 행을 현재 트랜잭션에 추가한다."""
        appeal = Appeal(report_id=report_id, reason=reason, status="PENDING")
        self.repo.add(appeal)
        await self.db.flush()
        return appeal

    async def _record_review_result(self, report: Report, action_type: str) -> None:
        """검토 조치가 완료된 뒤 결과와 알림을 현재 트랜잭션에 기록한다."""
        report.action_type = action_type
        report.status = "RESOLVED"
        await self._add_review_notifications(report, action_type)

    async def _add_review_notifications(self, report: Report, action_type: str) -> None:
        """검토 결과 알림을 현재 트랜잭션에 추가한다."""
        reporters = await self.repo.submission_reporters(report.report_id)
        result_message = (
            "신고하신 내역이 반려되었습니다."
            if action_type == "REJECT"
            else "신고하신 내역에 대해 조치가 완료되었습니다."
        )
        for reporter_id in reporters:
            self.db.add(
                Notification(
                    member_id=reporter_id,
                    type="REPORT_RESULT",
                    message=result_message,
                    deeplink=f"/reports/{report.report_id}",
                    is_read=False,
                )
            )
        messages = {
            "WARN": f"경고 조치가 부여되었습니다. (사유: {report.reason})",
            "DELETE": "신고된 콘텐츠가 삭제되었습니다.",
            "KICK": "독서방에서 영구 퇴장되었습니다.",
        }
        if report.target_member_id is not None and action_type in messages:
            self.db.add(
                Notification(
                    member_id=report.target_member_id,
                    type="REPORT_SANCTION",
                    message=messages[action_type],
                    deeplink=None if action_type == "KICK" else f"/reports/{report.report_id}",
                    is_read=False,
                )
            )

    @staticmethod
    def _report_item(report: Report, bookroom_id: int) -> ReportItem:
        """기존 COMMENT/MEMO 저장 값도 응답에서는 소문자로 표시한다."""
        return ReportItem(
            report_id=report.report_id,
            bookroom_id=bookroom_id,
            target_type=report.target_type.lower(),
            target_id=report.target_id,
            reason=report.reason,
            status=report.status,
            action_type=report.action_type,
            created_at=report.created_at,
        )

    @staticmethod
    def _appeal_item(appeal: Appeal | None) -> AppealItem | None:
        if appeal is None:
            return None
        return AppealItem(
            appeal_id=appeal.appeal_id,
            reason=appeal.reason,
            status=appeal.status,
            created_at=appeal.created_at,
        )

    def _report_detail(
        self,
        report: Report,
        bookroom_id: int,
        reporter: ReportMember | None,
        target_member: ReportMember | None,
        target_content: str | None,
        appeal: Appeal | None,
    ) -> ReportDetail:
        return ReportDetail(
            **self._report_item(report, bookroom_id).model_dump(),
            reporter=reporter,
            target_member=target_member,
            target_content=target_content,
            appeal=self._appeal_item(appeal),
        )
