"""Preserve the room reference for reports after content deletion.

Revision ID: d82f4b7a9c31
Revises: c41e5aca8952
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d82f4b7a9c31"
down_revision: str | None = "c41e5aca8952"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("report", sa.Column("bookroom_id", sa.Integer(), nullable=True))
    op.create_index("ix_report_bookroom_id", "report", ["bookroom_id"])
    op.execute(
        sa.text("""
        UPDATE report SET bookroom_id = memo.bookroom_id
        FROM memo
        WHERE lower(report.target_type) = 'memo' AND report.target_id = memo.memo_id
    """)
    )
    op.execute(
        sa.text("""
        UPDATE report SET bookroom_id = memo.bookroom_id
        FROM comment JOIN memo ON comment.memo_id = memo.memo_id
        WHERE lower(report.target_type) = 'comment' AND report.target_id = comment.comment_id
    """)
    )


def downgrade() -> None:
    op.drop_index("ix_report_bookroom_id", table_name="report")
    op.drop_column("report", "bookroom_id")
