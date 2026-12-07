"""add notification deadline dedupe

Revision ID: 7e9c2a4f1d63
Revises: 4c8e1b2d7a90
"""

import hashlib
import re
from datetime import date

from alembic import context, op
import sqlalchemy as sa


revision = "7e9c2a4f1d63"
down_revision = "4c8e1b2d7a90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "notifications",
        sa.Column("deadline_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "notifications",
        sa.Column("deadline_key", sa.String(length=64), nullable=True),
    )

    bind = op.get_bind()
    if context.is_offline_mode():
        op.create_index(
            "ix_notifications_deadline_date",
            "notifications",
            ["deadline_date"],
        )
        op.create_index(
            "ix_notifications_deadline_key",
            "notifications",
            ["deadline_key"],
            unique=True,
        )
        return
    notifications = sa.table(
        "notifications",
        sa.column("id", sa.Integer()),
        sa.column("user_id", sa.Integer()),
        sa.column("case_id", sa.Integer()),
        sa.column("notification_type", sa.String()),
        sa.column("title", sa.String()),
        sa.column("deadline_date", sa.Date()),
        sa.column("deadline_key", sa.String()),
    )

    rows = bind.execute(
        sa.select(
            notifications.c.id,
            notifications.c.user_id,
            notifications.c.case_id,
            notifications.c.notification_type,
            notifications.c.title,
        ).where(notifications.c.notification_type == "deadline")
    ).mappings()

    key_ids: dict[str, int] = {}
    duplicate_ids: list[int] = []
    date_pattern = re.compile(r"(?:due\s+)?(\d{4}-\d{2}-\d{2})$")

    for row in rows:
        match = date_pattern.search((row["title"] or "").strip())
        if row["case_id"] is None or match is None:
            continue
        try:
            deadline_date = date.fromisoformat(match.group(1))
        except ValueError:
            continue

        logical_key = (
            f"deadline:{row['user_id']}:{row['case_id']}:"
            f"{deadline_date.isoformat()}"
        )
        deadline_key = hashlib.sha256(logical_key.encode("utf-8")).hexdigest()

        bind.execute(
            sa.update(notifications)
            .where(notifications.c.id == row["id"])
            .values(
                deadline_date=deadline_date,
                deadline_key=deadline_key,
            )
        )

        existing_id = key_ids.get(deadline_key)
        if existing_id is None:
            key_ids[deadline_key] = row["id"]
        else:
            duplicate_ids.append(row["id"])

    if duplicate_ids:
        bind.execute(
            sa.delete(notifications).where(
                notifications.c.id.in_(duplicate_ids)
            )
        )

    op.create_index(
        "ix_notifications_deadline_date",
        "notifications",
        ["deadline_date"],
    )
    op.create_index(
        "ix_notifications_deadline_key",
        "notifications",
        ["deadline_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notifications_deadline_key",
        table_name="notifications",
    )
    op.drop_index(
        "ix_notifications_deadline_date",
        table_name="notifications",
    )
    op.drop_column("notifications", "deadline_key")
    op.drop_column("notifications", "deadline_date")
