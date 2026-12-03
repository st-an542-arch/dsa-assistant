"""Keep every deleted chat in the trash until the daily cleanup.

Revision ID: 2f7d1c9a4b10
Revises: 1b62ce479001
"""

import sqlalchemy as sa
from alembic import op

revision = "2f7d1c9a4b10"
down_revision = "1b62ce479001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("uq_chats_last_deleted_per_user", table_name="chats")
    op.create_index("idx_chats_deleted_at", "chats", ["user_id", "deleted_at"])


def downgrade() -> None:
    op.execute(
        "DELETE FROM chats WHERE deleted_at IS NOT NULL AND chat_id NOT IN "
        "(SELECT DISTINCT ON (user_id) chat_id FROM chats "
        "WHERE deleted_at IS NOT NULL ORDER BY user_id, deleted_at DESC, chat_id DESC)"
    )
    op.drop_index("idx_chats_deleted_at", table_name="chats")
    op.create_index(
        "uq_chats_last_deleted_per_user",
        "chats",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NOT NULL"),
    )