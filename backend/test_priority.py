from datetime import date, datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
import priority_service
from ai_service.priority_assessment import (
    CasePriorityPrediction,
    PriorityAssessmentUnavailable,
)
from priority_service import (
    recalculate_case_priority,
    recalculate_time_sensitive_priorities,
    score_priority,
)
from test_auth import _create_test_user, _login_and_get_csrf
from test_tasks import _submit_case


def test_priority_score_classifications_and_component_limits():
    now = datetime(2026, 1, 10, 12, tzinfo=timezone.utc)
    cases = [
        ("low", "routine", 1, None, False, "low", 10),
        ("medium", "soon", 5, None, False, "medium", 33),
        ("high", "immediate", 5, None, False, "high", 60),
        ("critical", "immediate", 16, date(2026, 1, 9), True, "critical", 100),
    ]

    with pytest.raises(ValueError, match="assessed severity"):
        score_priority(
            "unassessed",
            "routine",
            now - timedelta(days=1),
            None,
            now=now,
        )

    for severity, urgency, age, deadline, repeated, level, score in cases:
        result = score_priority(
            severity,
            urgency,
            now - timedelta(days=age),
            deadline,
            repeated_unresolved=repeated,
            now=now,
        )
        assert result["level"] == level
        assert result["score"] == score
        assert 0 <= result["score"] <= 100


def test_deadline_and_waiting_time_increase_priority_score():
    now = datetime(2026, 1, 10, 12, tzinfo=timezone.utc)
    created = now - timedelta(days=1)
    baseline = score_priority("low", "routine", created, None, now=now)
    due_today = score_priority(
        "low", "routine", created, date(2026, 1, 10), now=now
    )
    overdue = score_priority(
        "low", "routine", created, date(2026, 1, 9), now=now
    )
    waited = score_priority(
        "low", "routine", now - timedelta(days=15), None, now=now
    )

    assert due_today["score"] > baseline["score"]
    assert overdue["score"] > due_today["score"]
    assert waited["waiting_score"] == 15
    assert waited["score"] > baseline["score"]


def test_scheduled_recalculation_updates_waiting_time(test_client, test_student):
    case = _submit_case(test_client, test_student)
    from auth.dependencies import get_db
    from main import app
    import models

    db_generator = app.dependency_overrides[get_db]()
    db = next(db_generator)
    try:
        stored_case = db.query(models.Case).filter_by(id=case["id"]).one()
        now = datetime.now(timezone.utc)
        stored_case.severity = "low"
        stored_case.priority_assessment_status = "staff_assessed"
        stored_case.priority_source = "staff_assessed"
        stored_case.created_at = now - timedelta(days=15)
        db.commit()
        changed_count = recalculate_time_sensitive_priorities(db, now=now)
        db.refresh(stored_case)
        assert changed_count == 1
        assert stored_case.priority_score == 25
        assert stored_case.priority_level == "low"
    finally:
        db_generator.close()


def test_admin_override_student_permissions_and_audit(test_client, test_student):
    case = _submit_case(test_client, test_student)
    _submit_case(test_client, test_student, title="Related unresolved case")
    admin_id = _create_test_user("admin", "priority-admin@example.com")
    admin_csrf = _login_and_get_csrf(test_client, "priority-admin@example.com")

    student_csrf = _login_and_get_csrf(
        test_client, test_student["email"], test_student["password"]
    )
    denied = test_client.patch(
        f"/api/v1/admin/cases/{case['id']}/priority",
        json={"priority_level": "critical", "reason": "Manual review"},
        headers={"X-CSRF-Token": student_csrf},
    )
    assert denied.status_code == 403

    admin_csrf = _login_and_get_csrf(test_client, "priority-admin@example.com")
    changed = test_client.patch(
        f"/api/v1/admin/cases/{case['id']}/priority",
        json={"priority_level": "low", "reason": "Administrator review"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert changed.status_code == 200
    assert changed.json()["case"]["priority_override"] is True
    assert changed.json()["case"]["manual_priority"] == "low"

    inputs = test_client.patch(
        f"/api/v1/cases/{case['id']}/priority-inputs",
        json={
            "severity": "critical",
            "urgency": "immediate",
            "deadline_date": (date.today() - timedelta(days=1)).isoformat(),
            "reason": "Verified during administrator review",
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert inputs.status_code == 200
    assert inputs.json()["case"]["priority_override"] is True
    assert inputs.json()["case"]["priority_level"] == "low"
    assert inputs.json()["case"]["priority_score"] >= 80
    from auth.dependencies import get_db
    from main import app
    import models

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        recalculate_time_sensitive_priorities(db)
        db.commit()
        stored_case = db.query(models.Case).filter_by(id=case["id"]).one()
        assert stored_case.priority_override is True
        assert stored_case.priority_level == "low"
    finally:
        generator.close()

    history = test_client.get(
        f"/api/v1/cases/{case['id']}/priority-history"
    )
    assert history.status_code == 200
    assert any(item["event_type"] == "manual_override" for item in history.json())
    assert any(
        item["event_type"] == "ai_assessment_unavailable"
        for item in history.json()
    )
    assert all(item["actor_user_id"] in (None, admin_id) for item in history.json())
    enabled_event = next(
        item for item in history.json()
        if item["event_type"] == "manual_override"
    )
    assert enabled_event["previous_override"] is False
    assert enabled_event["new_override"] is True
    assert enabled_event["previous_manual_priority"] is None
    assert enabled_event["new_manual_priority"] == "low"

    removed = test_client.request(
        "DELETE",
        f"/api/v1/admin/cases/{case['id']}/priority",
        json={"reason": "Return to calculated priority"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert removed.status_code == 200
    assert removed.json()["case"]["priority_override"] is False
    assert removed.json()["case"]["priority_level"] == "critical"
    removed_history = test_client.get(
        f"/api/v1/cases/{case['id']}/priority-history"
    ).json()
    removal_event = next(
        item for item in removed_history
        if item["event_type"] == "override_removed"
    )
    assert removal_event["previous_override"] is True
    assert removal_event["new_override"] is False
    assert removal_event["previous_manual_priority"] == "low"
    assert removal_event["new_manual_priority"] is None


def test_priority_filter_sort_statistics_and_coordinator_scope(
    test_client, test_student
):
    first = _submit_case(test_client, test_student, title="First case")
    second = _submit_case(test_client, test_student, title="Second case")
    admin_id = _create_test_user("admin", "priority-sort-admin@example.com")
    coordinator_id = _create_test_user(
        "coordinator", "priority-sort-coord@example.com"
    )
    admin_csrf = _login_and_get_csrf(
        test_client, "priority-sort-admin@example.com"
    )
    test_client.patch(
        f"/api/v1/admin/cases/{first['id']}/priority",
        json={"priority_level": "critical", "reason": "Review"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    test_client.patch(
        f"/api/v1/cases/{first['id']}/assign",
        json={"coordinator_id": coordinator_id},
        headers={"X-CSRF-Token": admin_csrf},
    )
    overdue = test_client.patch(
        f"/api/v1/cases/{second['id']}/priority-inputs",
        json={
            "severity": "low",
            "urgency": "routine",
            "deadline_date": (date.today() - timedelta(days=2)).isoformat(),
            "reason": "Set after review",
        },
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert overdue.status_code == 200

    _login_and_get_csrf(test_client, "priority-sort-coord@example.com")
    cases = test_client.get("/api/v1/coordinator/cases").json()
    assert cases[0]["id"] == first["id"]
    filtered = test_client.get(
        "/api/v1/coordinator/cases?priority_level=critical"
    ).json()
    assert [item["id"] for item in filtered] == [first["id"]]
    stats = test_client.get(
        "/api/v1/coordinator/cases/priority-statistics"
    ).json()
    assert stats["total_cases"] == 1
    assert stats["critical"] == 1
    assert stats["unresolved"] == 1

    admin_csrf = _login_and_get_csrf(
        test_client, "priority-sort-admin@example.com"
    )
    admin_filtered = test_client.get(
        "/api/v1/admin/cases?priority_level=critical"
    ).json()
    assert [item["id"] for item in admin_filtered] == [first["id"]]
    admin_stats = test_client.get(
        "/api/v1/admin/cases/priority-statistics"
    ).json()
    assert admin_stats["total_cases"] == 2
    assert admin_stats["critical"] == 1
    assert admin_stats["low"] == 0
    assert admin_stats["medium"] == 1
    assert admin_stats["overdue"] == 1
    assert admin_id is not None
    assert second["id"] != first["id"]


def test_department_priority_filter_sort_and_department_scope(
    test_client, test_student, monkeypatch
):
    critical_case = _submit_case(
        test_client, test_student, title="Critical CSE case"
    )
    high_case = _submit_case(test_client, test_student, title="High CSE case")
    medium_case = _submit_case(
        test_client, test_student, title="Medium CSE case"
    )
    low_case = _submit_case(test_client, test_student, title="Low CSE case")
    other_department_case = _submit_case(
        test_client, test_student, title="Critical EEE case"
    )

    def unavailable_assessment(**_kwargs):
        raise PriorityAssessmentUnavailable("Assessment unavailable.")

    monkeypatch.setattr(
        priority_service, "predict_case_priority", unavailable_assessment
    )
    awaiting_case = _submit_case(
        test_client, test_student, title="Awaiting review CSE case"
    )
    _create_test_user(
        "department_staff",
        "priority-cse-staff@example.com",
        department="CSE",
    )
    _create_test_user(
        "department_staff",
        "priority-eee-staff@example.com",
        department="EEE",
    )
    _create_test_user("admin", "priority-department-admin@example.com")
    admin_csrf = _login_and_get_csrf(
        test_client, "priority-department-admin@example.com"
    )

    for case, level, department in (
        (critical_case, "critical", "CSE"),
        (high_case, "high", "CSE"),
        (medium_case, "medium", "CSE"),
        (low_case, "low", "CSE"),
        (other_department_case, "critical", "EEE"),
    ):
        priority_update = test_client.patch(
            f"/api/v1/admin/cases/{case['id']}/priority",
            json={"priority_level": level, "reason": "Verified staff review"},
            headers={"X-CSRF-Token": admin_csrf},
        )
        assert priority_update.status_code == 200
        route_update = test_client.patch(
            f"/api/v1/cases/{case['id']}/department",
            json={"department": department},
            headers={"X-CSRF-Token": admin_csrf},
        )
        assert route_update.status_code == 200

    route_awaiting_case = test_client.patch(
        f"/api/v1/cases/{awaiting_case['id']}/department",
        json={"department": "CSE"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert route_awaiting_case.status_code == 200

    _login_and_get_csrf(test_client, "priority-cse-staff@example.com")
    department_cases = test_client.get("/api/v1/department/cases").json()
    assert [item["id"] for item in department_cases] == [
        critical_case["id"],
        high_case["id"],
        medium_case["id"],
        low_case["id"],
        awaiting_case["id"],
    ]
    assert department_cases[0]["priority_level"] == "critical"
    assert department_cases[0]["priority_source"] == "manual_override"

    for level, case in (
        ("critical", critical_case),
        ("high", high_case),
        ("medium", medium_case),
        ("low", low_case),
        ("awaiting_review", awaiting_case),
    ):
        filtered_cases = test_client.get(
            f"/api/v1/department/cases?priority_level={level}"
        ).json()
        assert [item["id"] for item in filtered_cases] == [case["id"]]

    _login_and_get_csrf(test_client, "priority-eee-staff@example.com")
    eee_cases = test_client.get("/api/v1/department/cases").json()
    assert [item["id"] for item in eee_cases] == [other_department_case["id"]]


def test_coordinator_priority_inputs_are_assignment_scoped(
    test_client, test_student
):
    assigned = _submit_case(test_client, test_student, title="Assigned case")
    other = _submit_case(test_client, test_student, title="Unassigned case")
    coordinator_id = _create_test_user(
        "coordinator", "priority-scope-coord@example.com"
    )
    admin_id = _create_test_user("admin", "priority-scope-admin@example.com")
    admin_csrf = _login_and_get_csrf(
        test_client, "priority-scope-admin@example.com"
    )
    test_client.patch(
        f"/api/v1/cases/{assigned['id']}/assign",
        json={"coordinator_id": coordinator_id},
        headers={"X-CSRF-Token": admin_csrf},
    )

    coordinator_csrf = _login_and_get_csrf(
        test_client, "priority-scope-coord@example.com"
    )
    payload = {"severity": "high", "reason": "Reviewed by coordinator"}
    denied = test_client.patch(
        f"/api/v1/cases/{other['id']}/priority-inputs",
        json=payload,
        headers={"X-CSRF-Token": coordinator_csrf},
    )
    assert denied.status_code == 404
    changed = test_client.patch(
        f"/api/v1/cases/{assigned['id']}/priority-inputs",
        json=payload,
        headers={"X-CSRF-Token": coordinator_csrf},
    )
    assert changed.status_code == 200
    assert changed.json()["case"]["severity"] == "high"

    student_csrf = _login_and_get_csrf(
        test_client, test_student["email"], test_student["password"]
    )
    student_attempt = test_client.patch(
        f"/api/v1/cases/{assigned['id']}/priority-inputs",
        json=payload,
        headers={"X-CSRF-Token": student_csrf},
    )
    assert student_attempt.status_code == 403
    assert admin_id is not None


def test_repeated_unresolved_cases_recalculate_when_created_and_closed(
    test_client, test_student
):
    first = _submit_case(test_client, test_student, title="First related case")
    second = _submit_case(test_client, test_student, title="Second related case")
    admin_id = _create_test_user("admin", "priority-repeat-admin@example.com")
    admin_csrf = _login_and_get_csrf(
        test_client, "priority-repeat-admin@example.com"
    )
    for case in (first, second):
        response = test_client.patch(
            f"/api/v1/cases/{case['id']}/priority-inputs",
            json={
                "severity": "low",
                "urgency": "routine",
                "reason": "Staff verified a routine support request.",
            },
            headers={"X-CSRF-Token": admin_csrf},
        )
        assert response.status_code == 200

    coordinator_id = _create_test_user(
        "coordinator", "priority-repeat-coord@example.com"
    )
    initial_cases = {
        item["id"]: item for item in test_client.get("/api/v1/admin/cases").json()
    }
    assert initial_cases[first["id"]]["priority_score"] == 20
    assert initial_cases[second["id"]]["priority_score"] == 20
    test_client.patch(
        f"/api/v1/cases/{second['id']}/assign",
        json={"coordinator_id": coordinator_id},
        headers={"X-CSRF-Token": admin_csrf},
    )
    coordinator_csrf = _login_and_get_csrf(
        test_client, "priority-repeat-coord@example.com"
    )
    closed = test_client.patch(
        f"/api/v1/coordinator/cases/{second['id']}/status",
        json={"status": "closed", "closure_outcome": "Support completed."},
        headers={"X-CSRF-Token": coordinator_csrf},
    )
    assert closed.status_code == 200

    _login_and_get_csrf(test_client, "priority-repeat-admin@example.com")
    admin_cases = {
        item["id"]: item for item in test_client.get("/api/v1/admin/cases").json()
    }
    assert admin_cases[first["id"]]["priority_score"] == 10
    assert admin_cases[second["id"]]["status"] == "closed"
    assert admin_id is not None


def test_verified_safety_escalation_is_critical_and_not_active_after_close(
    test_client, test_student
):
    case = _submit_case(test_client, test_student)
    coordinator_id = _create_test_user(
        "coordinator", "priority-safety-coord@example.com"
    )
    admin_id = _create_test_user("admin", "priority-safety-admin@example.com")
    admin_csrf = _login_and_get_csrf(
        test_client, "priority-safety-admin@example.com"
    )
    test_client.patch(
        f"/api/v1/cases/{case['id']}/assign",
        json={"coordinator_id": coordinator_id},
        headers={"X-CSRF-Token": admin_csrf},
    )
    _login_and_get_csrf(test_client, "priority-safety-coord@example.com")

    not_verified = test_client.post(
        f"/api/v1/cases/{case['id']}/urgent-escalation",
        json={"reason": "Review required", "verified": False},
        headers={
            "X-CSRF-Token": _login_and_get_csrf(
                test_client, "priority-safety-coord@example.com"
            )
        },
    )
    assert not_verified.status_code == 422
    csrf = _login_and_get_csrf(
        test_client, "priority-safety-coord@example.com"
    )
    escalated = test_client.post(
        f"/api/v1/cases/{case['id']}/urgent-escalation",
        json={
            "reason": "Immediate concern verified by coordinator",
            "verified": True,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert escalated.status_code == 200
    assert escalated.json()["case"]["urgent_escalated"] is True
    assert escalated.json()["case"]["priority_level"] == "critical"
    assert escalated.json()["case"]["priority_score"] == 100

    acknowledged = test_client.post(
        f"/api/v1/cases/{case['id']}/urgent-escalation/acknowledge",
        json={"reason": "Coordinator has taken ownership"},
        headers={"X-CSRF-Token": csrf},
    )
    assert acknowledged.status_code == 200
    assert acknowledged.json()["case"]["urgent_acknowledged"] is True

    closed = test_client.patch(
        f"/api/v1/coordinator/cases/{case['id']}/status",
        json={"status": "closed", "closure_outcome": "Support completed."},
        headers={"X-CSRF-Token": csrf},
    )
    assert closed.status_code == 200
    assert closed.json()["case"]["urgent_escalated"] is False
    history = test_client.get(
        f"/api/v1/cases/{case['id']}/priority-history"
    )
    event_types = [item["event_type"] for item in history.json()]
    assert "urgent_escalation_triggered" in event_types
    assert "urgent_escalation_acknowledged" in event_types
    assert admin_id is not None


def test_priority_migration_preserves_existing_cases():
    migration_file = (
        Path(__file__).parent
        / "alembic"
        / "versions"
        / "b5d77c2a4190_add_case_priority_management.py"
    )
    spec = spec_from_file_location("case_priority_migration", migration_file)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    users = sa.Table(
        "users",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
    )
    cases = sa.Table(
        "cases",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("priority", sa.String(20), nullable=False),
        sa.Column("ai_predicted_category", sa.String(50), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    metadata.create_all(engine)

    with engine.begin() as connection:
        connection.execute(
            cases.insert().values(
                id=12,
                category="academic",
                title="Existing case",
                description="Existing case description",
                status="submitted",
                priority="high",
                ai_predicted_category="academic_support",
            )
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

        updated = connection.execute(
            sa.text(
                "SELECT priority, ai_predicted_category, severity, urgency, "
                "priority_score, priority_level, priority_override "
                "FROM cases WHERE id = 12"
            )
        ).one()
        assert tuple(updated) == (
            "high",
            "academic_support",
            "unassessed",
            "routine",
            0,
            "low",
            0,
        )
        assert connection.execute(
            sa.text("SELECT COUNT(*) FROM case_priority_audits")
        ).scalar_one() == 0

        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()
        old_case = connection.execute(
            sa.text("SELECT priority, ai_predicted_category FROM cases WHERE id = 12")
        ).one()
        assert tuple(old_case) == ("high", "academic_support")

    engine.dispose()


def test_case_submission_uses_advisory_prediction_and_persists_history(
    test_client,
    test_student,
    monkeypatch,
):
    received_context = {}

    def prediction(**kwargs):
        received_context.update(kwargs)
        return CasePriorityPrediction(
            recommended_priority="medium",
            severity="high",
            urgency="soon",
            confidence=0.91,
            explanation="High severity with time-sensitive support needs.",
            assessment_status="assessed",
            severity_indicators=["falling behind in coursework"],
            urgency_indicators=["needs support this term"],
        )

    monkeypatch.setattr(
        priority_service,
        "predict_case_priority",
        prediction,
    )
    case = _submit_case(
        test_client,
        test_student,
        title="Exam stress and attendance",
        description="I am struggling to keep up with coursework this term.",
        category="academic",
    )

    assert case["priority_assessment_status"] == "ai_assessed"
    assert case["priority_source"] == "ai"
    assert case["severity"] == "high"
    assert case["urgency"] == "soon"
    assert case["priority_score"] == 38
    assert case["priority_level"] == "medium"
    assert case["priority_confidence"] == 0.91
    assert "time-sensitive" in case["priority_explanation"]
    assert "AI-recommended priority: Medium" in case["priority_explanation"]
    assert "Reported severity indicators:" in case["priority_explanation"]
    assert "Reported urgency indicators:" in case["priority_explanation"]
    assert "Assessment source: Groq." in case["priority_explanation"]
    assert received_context["title"] == "Exam stress and attendance"
    assert received_context["description"] == (
        "I am struggling to keep up with coursework this term."
    )
    assert received_context["category"] == "academic"
    assert (
        received_context["ai_category"] is None
        or isinstance(received_context["ai_category"], str)
    )
    assert set(received_context) == {
        "title",
        "description",
        "category",
        "ai_category",
    }

    from auth.dependencies import get_db
    from main import app
    import models

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        history = (
            db.query(models.CaseAIPriorityAssessment)
            .filter_by(case_id=case["id"])
            .one()
        )
        assert history.assessment_status == "assessed"
        assert history.severity == "high"
        assert history.priority_level == "medium"
        assert "AI-recommended priority: Medium" in history.explanation
    finally:
        generator.close()


def test_case_submission_is_visible_and_notifies_admin_once(
    test_client, test_student, monkeypatch
):
    import models
    import notifications
    from auth.dependencies import get_db
    from main import app

    admin_id = _create_test_user(
        "admin", "case-submission-admin@example.com"
    )
    websocket_events = []
    monkeypatch.setattr(
        notifications.connection_manager,
        "send_personal_notification_sync",
        lambda user_id, payload: websocket_events.append((user_id, payload)),
    )

    case = _submit_case(
        test_client,
        test_student,
        title="Student-private title",
        description="Student-private details that should not enter the alert.",
    )

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        stored_case = db.query(models.Case).filter_by(id=case["id"]).one()
        assert stored_case.status == "submitted"
        assert stored_case.assigned_coordinator_id is None
        assert stored_case.department is None
        assert stored_case.student_id is not None
    finally:
        generator.close()

    assert test_client.get("/api/v1/admin/cases").status_code == 403
    _login_and_get_csrf(test_client, "case-submission-admin@example.com")

    admin_cases = test_client.get("/api/v1/admin/cases")
    assert admin_cases.status_code == 200
    visible_case = next(
        item for item in admin_cases.json() if item["id"] == case["id"]
    )
    assert visible_case["status"] == "submitted"
    assert visible_case["assigned_coordinator_id"] is None
    assert "student_name" not in visible_case
    assert "student_email" not in visible_case

    admin_notifications = [
        item
        for item in test_client.get("/api/v1/notifications").json()
        if item["case_id"] == case["id"]
        and item["notification_type"] == "case_submitted"
    ]
    assert len(admin_notifications) == 1
    notification = admin_notifications[0]
    assert notification["title"] == "New case submitted"
    assert notification["message"] == (
        f"Case #{case['id']} was submitted and is ready for staff review "
        "in your authorized workspace."
    )
    assert "Student-private" not in notification["message"]
    assert test_client.get(
        "/api/v1/notifications/unread-count"
    ).json() == {"unread": 1}
    admin_events = [
        payload
        for recipient_id, payload in websocket_events
        if recipient_id == admin_id
    ]
    assert len(admin_events) == 1
    assert admin_events[0]["id"] == notification["id"]
    assert admin_events[0]["case_id"] == case["id"]
    assert admin_events[0]["notification_type"] == "case_submitted"
    assert admin_events[0]["message"] == notification["message"]
    assert admin_events[0]["is_read"] is False

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        stored_case = db.query(models.Case).filter_by(id=case["id"]).one()
        assert notifications.notify_case_submitted(db, stored_case) == 0
    finally:
        generator.close()

    assert len(
        [
            item
            for item in test_client.get("/api/v1/notifications").json()
            if item["case_id"] == case["id"]
            and item["notification_type"] == "case_submitted"
        ]
    ) == 1
    assert sum(
        recipient_id == admin_id for recipient_id, _ in websocket_events
    ) == 1


def test_unavailable_ai_keeps_case_and_marks_staff_review(
    test_client,
    test_student,
):
    case = _submit_case(test_client, test_student)

    assert case["priority_assessment_status"] == "awaiting_review"
    assert case["priority_level"] == "awaiting_review"
    assert case["priority_score"] is None
    assert case["priority_source"] == "awaiting_review"
    assert "staff review" in case["priority_explanation"].lower()

    from auth.dependencies import get_db
    from main import app
    import models

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        stored = db.query(models.Case).filter_by(id=case["id"]).one()
        assert stored.id == case["id"]
        history = (
            db.query(models.CaseAIPriorityAssessment)
            .filter_by(case_id=case["id"])
            .one()
        )
        assert history.assessment_status == "unavailable"
    finally:
        generator.close()


def test_unassessed_legacy_case_is_review_not_low(
    test_client,
    test_student,
):
    case = _submit_case(test_client, test_student)
    from auth.dependencies import get_db
    from main import app
    import models

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        stored_case = db.query(models.Case).filter_by(id=case["id"]).one()
        stored_case.severity = "unassessed"
        stored_case.priority_score = 0
        stored_case.priority_level = "low"
        stored_case.priority = "low"
        stored_case.priority_assessment_status = "legacy"
        stored_case.priority_source = "legacy"
        stored_case.priority_input_hash = None
        stored_case.priority_explanation = None
        db.commit()
    finally:
        generator.close()

    _create_test_user("admin", "legacy-priority-admin@example.com")
    _login_and_get_csrf(test_client, "legacy-priority-admin@example.com")
    all_cases = test_client.get("/api/v1/admin/cases").json()
    visible_case = next(item for item in all_cases if item["id"] == case["id"])
    assert visible_case["priority_level"] == "awaiting_review"
    assert visible_case["priority_score"] is None
    assert visible_case["priority_assessment_status"] == "awaiting_review"
    assert visible_case["priority_source"] == "awaiting_review"
    assert case["id"] in {
        item["id"]
        for item in test_client.get(
            "/api/v1/admin/cases?priority_level=awaiting_review"
        ).json()
    }
    assert case["id"] not in {
        item["id"]
        for item in test_client.get(
            "/api/v1/admin/cases?priority_level=low"
        ).json()
    }
    statistics = test_client.get(
        "/api/v1/admin/cases/priority-statistics"
    ).json()
    assert statistics["low"] == 0
    assert statistics["awaiting_review"] == 1

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        stored_case = db.query(models.Case).filter_by(id=case["id"]).one()
        assert recalculate_case_priority(
            db, stored_case, reason="legacy_case_review"
        )
        db.commit()
        db.refresh(stored_case)
        assert stored_case.priority_level == "awaiting_review"
        assert stored_case.priority_assessment_status == "awaiting_review"
    finally:
        generator.close()


def test_staff_case_deep_links_are_exact_and_role_scoped(
    test_client,
    test_student,
):
    case = _submit_case(
        test_client,
        test_student,
        title="Student case",
        description=f"Private contact: {test_student['email']}",
    )
    other_case = _submit_case(
        test_client,
        test_student,
        title="Another case",
    )
    coordinator_id = _create_test_user(
        "coordinator", "deep-link-coordinator@example.com"
    )
    _create_test_user(
        "department_staff",
        "deep-link-cse@example.com",
        department="CSE",
    )
    _create_test_user(
        "department_staff",
        "deep-link-eee@example.com",
        department="EEE",
    )
    _create_test_user("admin", "deep-link-admin@example.com")
    admin_csrf = _login_and_get_csrf(
        test_client, "deep-link-admin@example.com"
    )
    assert test_client.patch(
        f"/api/v1/cases/{case['id']}/assign",
        json={"coordinator_id": coordinator_id},
        headers={"X-CSRF-Token": admin_csrf},
    ).status_code == 200
    assert test_client.patch(
        f"/api/v1/cases/{case['id']}/department",
        json={"department": "CSE"},
        headers={"X-CSRF-Token": admin_csrf},
    ).status_code == 200

    admin_case = test_client.get(
        f"/api/v1/admin/cases/{case['id']}"
    )
    assert admin_case.status_code == 200
    assert admin_case.json()["id"] == case["id"]
    assert "description" not in admin_case.json()
    assert test_student["email"] not in admin_case.json()["summary"]
    assert test_client.get(
        "/api/v1/admin/cases/999999"
    ).status_code == 404

    student_csrf = _login_and_get_csrf(
        test_client, test_student["email"], test_student["password"]
    )
    assert student_csrf
    assert test_client.get(
        f"/api/v1/admin/cases/{case['id']}"
    ).status_code == 403

    _login_and_get_csrf(test_client, "deep-link-coordinator@example.com")
    coordinator_case = test_client.get(
        f"/api/v1/coordinator/cases/{case['id']}"
    )
    assert coordinator_case.status_code == 200
    assert coordinator_case.json()["id"] == case["id"]
    assert test_client.get(
        f"/api/v1/coordinator/cases/{other_case['id']}"
    ).status_code == 404

    _login_and_get_csrf(test_client, "deep-link-cse@example.com")
    department_case = test_client.get(
        f"/api/v1/department/cases/{case['id']}"
    )
    assert department_case.status_code == 200
    assert department_case.json()["id"] == case["id"]

    _login_and_get_csrf(test_client, "deep-link-eee@example.com")
    assert test_client.get(
        f"/api/v1/department/cases/{case['id']}"
    ).status_code == 404


@pytest.mark.parametrize(
    ("category", "title", "description"),
    [
        (
            "ragging_bullying",
            "Bullying concern",
            "I am being bullied in the hostel and feel unsafe.",
        ),
        (
            "emotional_support",
            "Emotional stress",
            "I am under severe emotional stress and need support.",
        ),
        (
            "academic",
            "Academic query",
            "Could someone explain the examination schedule?",
        ),
        (
            "hostel",
            "Hostel concern",
            "The water supply in my hostel room is not working.",
        ),
    ],
)
def test_unavailable_assessment_never_turns_distinct_cases_low(
    test_client,
    test_student,
    category,
    title,
    description,
):
    case = _submit_case(
        test_client,
        test_student,
        category=category,
        title=title,
        description=description,
    )

    assert case["priority_level"] == "awaiting_review"
    assert case["priority_score"] is None
    assert case["priority_assessment_status"] == "awaiting_review"
    assert case["priority_source"] == "awaiting_review"
    assert "staff review" in case["priority_explanation"].lower()


def test_local_case_analysis_failure_does_not_discard_submission(
    test_client,
    test_student,
    monkeypatch,
):
    import main

    def failed_analysis(**_kwargs):
        raise RuntimeError("local model unavailable")

    monkeypatch.setattr(main, "analyze_case", failed_analysis)
    case = _submit_case(test_client, test_student)

    assert case["priority_assessment_status"] == "awaiting_review"
    from auth.dependencies import get_db
    from main import app
    import models

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        stored_case = db.query(models.Case).filter_by(id=case["id"]).one()
        assert stored_case.routing_status == "pending_review"
        assert "analysis unavailable" in stored_case.ai_review_reason.lower()
    finally:
        generator.close()


def test_low_confidence_prediction_is_not_assigned_as_a_priority(
    test_client,
    test_student,
    monkeypatch,
):
    monkeypatch.setattr(
        priority_service,
        "predict_case_priority",
        lambda **_kwargs: CasePriorityPrediction(
            recommended_priority="critical",
            severity="critical",
            urgency="immediate",
            confidence=0.2,
            explanation="Insufficient verified information for triage.",
            assessment_status="assessed",
            severity_indicators=["severe distress reported"],
            urgency_indicators=["immediate support requested"],
        ),
    )
    case = _submit_case(test_client, test_student)

    assert case["priority_assessment_status"] == "awaiting_review"
    assert case["priority_level"] == "awaiting_review"
    assert case["priority_score"] is None
    assert case["severity"] == "unassessed"
    assert case["urgency"] == "routine"
    assert case["priority_confidence"] == 0.2


def test_changed_case_text_reassesses_once_but_unchanged_text_is_skipped(
    test_client,
    test_student,
    monkeypatch,
):
    case = _submit_case(test_client, test_student)
    calls = []

    def prediction(**_kwargs):
        calls.append(True)
        return CasePriorityPrediction(
            recommended_priority="medium",
            severity="medium",
            urgency="soon",
            confidence=0.88,
            explanation="Moderate severity with a timely support request.",
            assessment_status="assessed",
            severity_indicators=["moderate ongoing concern"],
            urgency_indicators=["support requested soon"],
        )

    monkeypatch.setattr(priority_service, "predict_case_priority", prediction)
    from auth.dependencies import get_db
    from main import app
    import models

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        stored_case = db.query(models.Case).filter_by(id=case["id"]).one()
        assert priority_service.reassess_changed_case_priorities(db) == 0
        assert calls == []

        stored_case.description = (
            "The case description changed and needs a fresh assessment."
        )
        db.commit()
        assert priority_service.reassess_changed_case_priorities(db) == 1
        assert len(calls) == 1
        history_count = (
            db.query(models.CaseAIPriorityAssessment)
            .filter_by(case_id=case["id"])
            .count()
        )
        assert history_count == 2
        assert priority_service.reassess_changed_case_priorities(db) == 0
        assert len(calls) == 1
    finally:
        generator.close()


def test_priority_schema_repair_migration_is_additive_and_idempotent():
    migration_file = (
        Path(__file__).parent
        / "alembic"
        / "versions"
        / "8a7c4d2e9f10_repair_priority_schema_and_ai_history.py"
    )
    spec = spec_from_file_location("priority_schema_repair", migration_file)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    sa.Table("users", metadata, sa.Column("id", sa.Integer, primary_key=True))
    cases = sa.Table(
        "cases",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("priority", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    metadata.create_all(engine)

    with engine.begin() as connection:
        connection.execute(
            cases.insert().values(
                id=44,
                title="Existing case",
                description="Keep this record",
                category="academic",
                status="submitted",
                priority="high",
                created_at=datetime(2026, 1, 1),
            )
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
            migration.upgrade()

        updated = connection.execute(
            sa.text(
                "SELECT id, priority, severity, urgency, "
                "priority_assessment_status FROM cases WHERE id = 44"
            )
        ).one()
        assert tuple(updated) == (
            44,
            "high",
            "unassessed",
            "routine",
            "legacy",
        )
        assert "case_ai_priority_assessments" in sa.inspect(
            connection
        ).get_table_names()

    engine.dispose()
