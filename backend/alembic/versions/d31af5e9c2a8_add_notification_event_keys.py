"""add idempotency keys to existing notifications

Revision ID: d31af5e9c2a8
Revises: b5d77c2a4190
"""

from alembic import op
import sqlalchemy as sa


revision = "d31af5e9c2a8"
down_revision = "b5d77c2a4190"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "notifications",
        sa.Column("event_key", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "uq_notifications_event_key",
        "notifications",
        ["event_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_notifications_event_key", table_name="notifications")
    op.drop_column("notifications", "event_key")
