"""Add per-reporter report submissions.

Revision ID: 8c2e5f7a901b
Revises: e1d6290d74dc
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8c2e5f7a901b"
down_revision: str | None = "e1d6290d74dc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    duplicate = connection.execute(
        sa.text(
            "SELECT 1 FROM report GROUP BY lower(target_type), target_id "
            "HAVING count(*) > 1 LIMIT 1"
        )
    ).first()
    if duplicate:
        raise RuntimeError(
            "동일 대상의 기존 report 행을 신고·이의제기 내역과 함께 정리한 후 다시 실행하세요."
        )
    invalid_reason = connection.execute(
        sa.text(
            "SELECT 1 FROM report WHERE reporter_id IS NOT NULL "
            "AND reason NOT IN ('SPOILER', 'ABUSE', 'SPAM', 'OTHER') LIMIT 1"
        )
    ).first()
    if invalid_reason:
        raise RuntimeError("기존 신고 사유를 확정된 코드값으로 정리한 후 다시 실행하세요.")

    op.execute(sa.text("UPDATE report SET target_type = lower(target_type)"))
    op.create_unique_constraint("uq_report_target", "report", ["target_type", "target_id"])
    op.create_table(
        "report_submission",
        sa.Column("submission_id", sa.Integer(), primary_key=True),
        sa.Column(
            "report_id",
            sa.Integer(),
            sa.ForeignKey("report.report_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reporter_id",
            sa.Integer(),
            sa.ForeignKey("member.member_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reason", sa.String(length=20), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("report_id", "reporter_id", name="uq_report_submission_reporter"),
    )
    op.create_index("ix_report_submission_report_id", "report_submission", ["report_id"])
    op.create_index("ix_report_submission_reporter_id", "report_submission", ["reporter_id"])
    op.execute(
        sa.text(
            "INSERT INTO report_submission (report_id, reporter_id, reason, created_at) "
            "SELECT report_id, reporter_id, reason, created_at FROM report "
            "WHERE reporter_id IS NOT NULL"
        )
    )


def downgrade() -> None:
    op.drop_table("report_submission")
    op.drop_constraint("uq_report_target", "report", type_="unique")
