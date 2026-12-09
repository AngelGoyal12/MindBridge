"""add human-supervised case priority management

Revision ID: b5d77c2a4190
Revises: 6f20338ab5cb
"""

from alembic import op
import sqlalchemy as sa


revision = "b5d77c2a4190"
down_revision = "6f20338ab5cb"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "cases",
        sa.Column(
            "severity",
            sa.String(length=20),
            server_default="unassessed",
            nullable=False,
        ),
    )
    op.add_column(
        "cases",
        sa.Column(
            "urgency",
            sa.String(length=20),
            server_default="routine",
            nullable=False,
        ),
    )
    op.add_column("cases", sa.Column("deadline_date", sa.Date(), nullable=True))
    op.add_column(
        "cases",
        sa.Column(
            "priority_score",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "cases",
        sa.Column(
            "priority_level",
            sa.String(length=20),
            server_default="low",
            nullable=False,
        ),
    )
    op.add_column(
        "cases",
        sa.Column(
            "priority_updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.execute(
        "UPDATE cases SET priority_updated_at = CURRENT_TIMESTAMP "
        "WHERE priority_updated_at IS NULL"
    )
    op.add_column(
        "cases",
        sa.Column(
            "priority_override",
            sa.Boolean(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "cases",
        sa.Column("manual_priority", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "cases",
        sa.Column(
            "urgent_escalated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "cases",
        sa.Column(
            "urgent_escalated_by_user_id",
            sa.Integer(),
            nullable=True,
        ),
    )
    op.add_column(
        "cases",
        sa.Column(
            "urgent_acknowledged_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "cases",
        sa.Column(
            "urgent_acknowledged_by_user_id",
            sa.Integer(),
            nullable=True,
        ),
    )
    with op.batch_alter_table("cases") as batch_op:
        batch_op.create_foreign_key(
            "fk_cases_urgent_escalated_by_user_id_users",
            "users",
            ["urgent_escalated_by_user_id"],
            ["id"],
        )
        batch_op.create_foreign_key(
            "fk_cases_urgent_acknowledged_by_user_id_users",
            "users",
            ["urgent_acknowledged_by_user_id"],
            ["id"],
        )
    op.create_index("ix_cases_severity", "cases", ["severity"])
    op.create_index("ix_cases_deadline_date", "cases", ["deadline_date"])
    op.create_index("ix_cases_priority_level", "cases", ["priority_level"])
    op.create_table(
        "case_priority_audits",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("previous_score", sa.Integer(), nullable=True),
        sa.Column("new_score", sa.Integer(), nullable=True),
        sa.Column("previous_level", sa.String(length=20), nullable=True),
        sa.Column("new_level", sa.String(length=20), nullable=True),
        sa.Column("previous_manual_priority", sa.String(length=20), nullable=True),
        sa.Column("new_manual_priority", sa.String(length=20), nullable=True),
        sa.Column("previous_override", sa.Boolean(), nullable=True),
        sa.Column(
            "new_override",
            sa.Boolean(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_case_priority_audits_id",
        "case_priority_audits",
        ["id"],
    )
    op.create_index(
        "ix_case_priority_audits_case_id",
        "case_priority_audits",
        ["case_id"],
    )
    op.create_index(
        "ix_case_priority_audits_actor_user_id",
        "case_priority_audits",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_case_priority_audits_event_type",
        "case_priority_audits",
        ["event_type"],
    )
    op.create_index(
        "ix_case_priority_audits_created_at",
        "case_priority_audits",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_case_priority_audits_created_at", table_name="case_priority_audits")
    op.drop_index("ix_case_priority_audits_event_type", table_name="case_priority_audits")
    op.drop_index("ix_case_priority_audits_actor_user_id", table_name="case_priority_audits")
    op.drop_index("ix_case_priority_audits_case_id", table_name="case_priority_audits")
    op.drop_index("ix_case_priority_audits_id", table_name="case_priority_audits")
    op.drop_table("case_priority_audits")
    op.drop_index("ix_cases_priority_level", table_name="cases")
    op.drop_index("ix_cases_deadline_date", table_name="cases")
    op.drop_index("ix_cases_severity", table_name="cases")
    with op.batch_alter_table("cases") as batch_op:
        batch_op.drop_constraint(
            "fk_cases_urgent_acknowledged_by_user_id_users",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "fk_cases_urgent_escalated_by_user_id_users",
            type_="foreignkey",
        )
        for column in (
            "urgent_acknowledged_by_user_id",
            "urgent_acknowledged_at",
            "urgent_escalated_by_user_id",
            "urgent_escalated_at",
            "manual_priority",
            "priority_override",
            "priority_updated_at",
            "priority_level",
            "priority_score",
            "deadline_date",
            "urgency",
            "severity",
        ):
            batch_op.drop_column(column)
