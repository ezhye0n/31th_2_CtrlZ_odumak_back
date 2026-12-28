"""Keep resolved reports and allow a new review cycle per target.

Revision ID: e97a13b40c62
Revises: d82f4b7a9c31
"""

import sqlalchemy as sa
from alembic import op

revision = "e97a13b40c62"
down_revision = "d82f4b7a9c31"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "report",
        sa.Column("auto_hidden_memo", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # 기존 자동 가림 건도 반려 시 복구할 수 있도록 표시한다.
    op.execute(
        sa.text("""
        UPDATE report SET auto_hidden_memo = true
        FROM memo
        WHERE report.target_type = 'memo' AND report.target_id = memo.memo_id
          AND report.status = 'ESCALATED' AND memo.is_hidden = true
          AND (SELECT count(*) FROM report_submission
               WHERE report_submission.report_id = report.report_id
                 AND report_submission.reason = 'SPOILER'
                 AND report_submission.reporter_id IS NOT NULL) >= 3
        """)
    )
    op.drop_constraint("uq_report_target", "report", type_="unique")
    op.create_index(
        "uq_report_active_target",
        "report",
        ["target_type", "target_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'RESOLVED'"),
    )


def downgrade() -> None:
    # 여러 검토 이력이 생긴 대상은 기존 고유 제약으로 되돌릴 수 없다.
    duplicate = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT 1 FROM report GROUP BY target_type, target_id HAVING count(*) > 1 LIMIT 1"
            )
        )
        .first()
    )
    if duplicate:
        raise RuntimeError("대상별 신고 이력이 여러 건이므로 기존 제약으로 되돌릴 수 없습니다.")
    op.drop_index("uq_report_active_target", table_name="report")
    op.create_unique_constraint("uq_report_target", "report", ["target_type", "target_id"])
    op.drop_column("report", "auto_hidden_memo")
