"""Add a single recoverable chat per user.

Revision ID: 1b62ce479001
Revises: 31ce0a952157
"""

import sqlalchemy as sa
from alembic import op

revision = "1b62ce479001"
down_revision = "31ce0a952157"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chats", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "uq_chats_last_deleted_per_user", "chats", ["user_id"], unique=True,
        postgresql_where=sa.text("deleted_at IS NOT NULL"),
    )


def downgrade() -> None:
    op.execute("DELETE FROM chats WHERE deleted_at IS NOT NULL")
    op.drop_index("uq_chats_last_deleted_per_user", table_name="chats")
    op.drop_column("chats", "deleted_at")