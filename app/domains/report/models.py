from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtMixin


class Report(Base, CreatedAtMixin):
    """신고 (ERD report)."""

    __tablename__ = "report"
    __table_args__ = (
        Index(
            "uq_report_active_target",
            "target_type",
            "target_id",
            unique=True,
            postgresql_where=text("status <> 'RESOLVED'"),
        ),
    )

    report_id: Mapped[int] = mapped_column(primary_key=True)
    # 원문이 삭제되어도 신고가 접수된 방을 조회할 수 있도록 보존한다.
    bookroom_id: Mapped[int | None] = mapped_column(Integer, index=True)
    # 회원 탈퇴(실제 삭제) 후에도 신고 기록은 남기도록 null 처리
    reporter_id: Mapped[int | None] = mapped_column(
        ForeignKey("member.member_id", ondelete="SET NULL"), index=True
    )
    target_member_id: Mapped[int | None] = mapped_column(
        ForeignKey("member.member_id", ondelete="SET NULL"), index=True
    )
    target_id: Mapped[int] = mapped_column(Integer)  # memo_id 또는 comment_id
    target_type: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    action_type: Mapped[str | None] = mapped_column(String(20))  # 반려/경고/콘텐츠삭제/강퇴
    auto_hidden_memo: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )


class Appeal(Base, CreatedAtMixin):
    """신고 처리에 대한 이의제기 (ERD appeal)."""

    __tablename__ = "appeal"

    appeal_id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("report.report_id", ondelete="CASCADE"), index=True
    )
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))


class ReportSubmission(Base, CreatedAtMixin):
    """신고 대상에 대한 신고자별 접수 내역."""

    __tablename__ = "report_submission"
    __table_args__ = (
        UniqueConstraint("report_id", "reporter_id", name="uq_report_submission_reporter"),
    )

    submission_id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("report.report_id", ondelete="CASCADE"), index=True
    )
    reporter_id: Mapped[int | None] = mapped_column(
        ForeignKey("member.member_id", ondelete="SET NULL"), index=True
    )
    reason: Mapped[str] = mapped_column(String(20))
    detail: Mapped[str | None] = mapped_column(Text)
