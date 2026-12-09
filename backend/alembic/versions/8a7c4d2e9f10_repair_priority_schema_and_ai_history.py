"""repair missing priority columns and add advisory AI assessment history

Revision ID: 8a7c4d2e9f10
Revises: f0b1c2d3e4a5
"""

from alembic import op
import sqlalchemy as sa


revision = "8a7c4d2e9f10"
down_revision = "f0b1c2d3e4a5"
branch_labels = None
depends_on = None


CASE_COLUMNS = {
    "severity": sa.Column(
        "severity",
        sa.String(length=20),
        nullable=False,
        server_default="unassessed",
    ),
    "urgency": sa.Column(
        "urgency",
        sa.String(length=20),
        nullable=False,
        server_default="routine",
    ),
    "deadline_date": sa.Column("deadline_date", sa.Date(), nullable=True),
    "priority_score": sa.Column(
        "priority_score",
        sa.Integer(),
        nullable=False,
        server_default="0",
    ),
    "priority_level": sa.Column(
        "priority_level",
        sa.String(length=20),
        nullable=False,
        server_default="low",
    ),
    "priority_updated_at": sa.Column(
        "priority_updated_at",
        sa.DateTime(timezone=True),
        nullable=True,
    ),
    "priority_override": sa.Column(
        "priority_override",
        sa.Boolean(),
        nullable=False,
        server_default=sa.text("0"),
    ),
    "manual_priority": sa.Column(
        "manual_priority",
        sa.String(length=20),
        nullable=True,
    ),
    "urgent_escalated_at": sa.Column(
        "urgent_escalated_at",
        sa.DateTime(timezone=True),
        nullable=True,
    ),
    "urgent_escalated_by_user_id": sa.Column(
        "urgent_escalated_by_user_id",
        sa.Integer(),
        nullable=True,
    ),
    "urgent_acknowledged_at": sa.Column(
        "urgent_acknowledged_at",
        sa.DateTime(timezone=True),
        nullable=True,
    ),
    "urgent_acknowledged_by_user_id": sa.Column(
        "urgent_acknowledged_by_user_id",
        sa.Integer(),
        nullable=True,
    ),
    "priority_assessment_status": sa.Column(
        "priority_assessment_status",
        sa.String(length=30),
        nullable=False,
        server_default="legacy",
    ),
    "priority_source": sa.Column(
        "priority_source",
        sa.String(length=30),
        nullable=False,
        server_default="legacy",
    ),
    "priority_confidence": sa.Column(
        "priority_confidence",
        sa.Float(),
        nullable=True,
    ),
    "priority_explanation": sa.Column(
        "priority_explanation",
        sa.Text(),
        nullable=True,
    ),
    "priority_input_hash": sa.Column(
        "priority_input_hash",
        sa.String(length=64),
        nullable=True,
    ),
    "priority_assessed_at": sa.Column(
        "priority_assessed_at",
        sa.DateTime(timezone=True),
        nullable=True,
    ),
}


def _ensure_case_columns() -> None:
    bind = op.get_bind()
    existing = {
        column["name"]
        for column in sa.inspect(bind).get_columns("cases")
    }
    for name, column in CASE_COLUMNS.items():
        if name not in existing:
            op.add_column("cases", column)

    indexes = {
        index["name"] for index in sa.inspect(bind).get_indexes("cases")
    }
    for name, columns in (
        ("ix_cases_severity", ["severity"]),
        ("ix_cases_deadline_date", ["deadline_date"]),
        ("ix_cases_priority_level", ["priority_level"]),
    ):
        if name not in indexes:
            op.create_index(name, "cases", columns)


def _ensure_priority_audit_table() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "case_priority_audits" not in inspector.get_table_names():
        op.create_table(
            "case_priority_audits",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("case_id", sa.Integer(), nullable=False),
            sa.Column("actor_user_id", sa.Integer(), nullable=True),
            sa.Column("event_type", sa.String(length=40), nullable=False),
            sa.Column("previous_score", sa.Integer(), nullable=True),
            sa.Column("new_score", sa.Integer(), nullable=True),
            sa.Column("previous_level", sa.String(length=20), nullable=True),
            sa.Column("new_level", sa.String(length=20), nullable=True),
            sa.Column(
                "previous_manual_priority",
                sa.String(length=20),
                nullable=True,
            ),
            sa.Column("new_manual_priority", sa.String(length=20), nullable=True),
            sa.Column("previous_override", sa.Boolean(), nullable=True),
            sa.Column(
                "new_override",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            ),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.ForeignKeyConstraint(
                ["case_id"],
                ["cases.id"],
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"]),
        )
    existing_indexes = {
        index["name"]
        for index in sa.inspect(bind).get_indexes("case_priority_audits")
    }
    for name, columns in (
        ("ix_case_priority_audits_case_id", ["case_id"]),
        ("ix_case_priority_audits_actor_user_id", ["actor_user_id"]),
        ("ix_case_priority_audits_event_type", ["event_type"]),
        ("ix_case_priority_audits_created_at", ["created_at"]),
    ):
        if name not in existing_indexes:
            op.create_index(name, "case_priority_audits", columns)


def _ensure_ai_assessment_table() -> None:
    bind = op.get_bind()
    if "case_ai_priority_assessments" in sa.inspect(bind).get_table_names():
        return
    op.create_table(
        "case_ai_priority_assessments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("assessment_status", sa.String(length=30), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=True),
        sa.Column("urgency", sa.String(length=20), nullable=True),
        sa.Column("priority_score", sa.Integer(), nullable=True),
        sa.Column("priority_level", sa.String(length=20), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_case_ai_priority_assessments_id",
        "case_ai_priority_assessments",
        ["id"],
    )
    op.create_index(
        "ix_case_ai_priority_assessments_case_id",
        "case_ai_priority_assessments",
        ["case_id"],
    )
    op.create_index(
        "ix_case_ai_priority_assessments_actor_user_id",
        "case_ai_priority_assessments",
        ["actor_user_id"],
    )
    op.create_index(
        "ix_case_ai_priority_assessments_input_hash",
        "case_ai_priority_assessments",
        ["input_hash"],
    )
    op.create_index(
        "ix_case_ai_priority_assessments_created_at",
        "case_ai_priority_assessments",
        ["created_at"],
    )


def upgrade() -> None:
    _ensure_case_columns()
    _ensure_priority_audit_table()
    _ensure_ai_assessment_table()


def downgrade() -> None:
    raise NotImplementedError(
        "The additive priority history migration is intentionally forward-only."
    )
