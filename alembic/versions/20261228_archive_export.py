"""Add stored archive exports.

Revision ID: e59b04ac2d17
Revises: e97a13b40c62
"""

import sqlalchemy as sa
from alembic import op

revision = "e59b04ac2d17"
down_revision = "e97a13b40c62"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "archive_export",
        sa.Column("export_id", sa.Integer(), primary_key=True),
        sa.Column(
            "member_id",
            sa.Integer(),
            sa.ForeignKey("member.member_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "bookroom_id",
            sa.Integer(),
            sa.ForeignKey("bookroom.bookroom_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("format", sa.String(10), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_archive_export_member_id", "archive_export", ["member_id"])
    op.create_index("ix_archive_export_bookroom_id", "archive_export", ["bookroom_id"])


def downgrade() -> None:
    op.drop_table("archive_export")
