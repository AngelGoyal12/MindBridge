import asyncio
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from auth.security import hash_password
from auth.dependencies import get_db
from main import app
import models
import notifications
import priority_service


def _create_user(db, name, email, role="student", department=None):
    user = models.User(
        name=name,
        email=email,
        password_hash=hash_password("TestPassword123!"),
        role=role,
        department=department,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _test_db(test_client):
    return next(app.dependency_overrides[get_db]())


def _login(test_client, email):
    response = test_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "TestPassword123!"},
    )
    assert response.status_code == 200
    return response


def _create_priority_case(
    db,
    student,
    coordinator=None,
    *,
    priority_level="low",
    status="in_progress",
):
    case = models.Case(
        student_id=student.id,
        assigned_coordinator_id=coordinator.id if coordinator else None,
        category="academic",
        title="Priority case",
        description="Sensitive case description must not be previewed.",
        status=status,
        priority_level=priority_level,
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return case


def _add_priority_audit(
    db,
    case,
    *,
    event_type="automatic",
    previous_level="low",
    new_level="high",
    reason=None,
):
    audit = models.CasePriorityAudit(
        case_id=case.id,
        event_type=event_type,
        previous_level=previous_level,
        new_level=new_level,
        reason=reason,
    )
    db.add(audit)
    db.commit()
    db.refresh(audit)
    return audit


def test_notification_routes_require_session_and_enforce_owner(test_client):
    db = _test_db(test_client)
    student_a = _create_user(db, "Student A", "student-a@example.com")
    student_b = _create_user(db, "Student B", "student-b@example.com")
    db.add(
        models.Notification(
            user_id=student_a.id,
            title="Private update",
            message="Available to Student A.",
            notification_type="case_status",
            is_read=False,
        )
    )
    db.commit()
    db.close()

    assert test_client.get("/api/v1/notifications").status_code == 401

    _login(test_client, "student-a@example.com")
    fetched = test_client.get("/api/v1/notifications")
    assert fetched.status_code == 200
    assert len(fetched.json()) == 1

    notification_id = fetched.json()[0]["id"]
    mark = test_client.patch(
        f"/api/v1/notifications/{notification_id}/read"
    )
    assert mark.status_code == 200
    assert mark.json()["is_read"] is True

    unread = test_client.get("/api/v1/notifications/unread-count")
    assert unread.status_code == 200
    assert unread.json()["unread"] == 0

    _login(test_client, "student-b@example.com")
    other = test_client.patch(
        f"/api/v1/notifications/{notification_id}/read"
    )
    assert other.status_code == 404
    assert test_client.delete(
        f"/api/v1/notifications/{notification_id}"
    ).status_code == 404


def test_mark_all_read_persists_for_authenticated_user(test_client):
    db = _test_db(test_client)
    student = _create_user(db, "Student", "student-all@example.com")
    for index in range(2):
        db.add(
            models.Notification(
                user_id=student.id,
                title=f"Update {index}",
                message="General update.",
                notification_type="case_status",
                is_read=False,
            )
        )
    db.commit()
    db.close()

    _login(test_client, "student-all@example.com")
    response = test_client.patch("/api/v1/notifications/read-all")
    assert response.status_code == 200
    assert response.json()["updated"] == 2
    assert test_client.get(
        "/api/v1/notifications/unread-count"
    ).json()["unread"] == 0


def test_department_role_is_isolated_from_other_department(test_client):
    db = _test_db(test_client)
    staff_a = _create_user(
        db,
        "Counselor",
        "counselor@example.com",
        role="department_staff",
        department="Counselling",
    )
    staff_b = _create_user(
        db,
        "Accounts",
        "accounts@example.com",
        role="department_staff",
        department="Accounts",
    )
    db.add(
        models.Notification(
            user_id=staff_a.id,
            title="Staff update",
            message="For Counselling staff.",
            notification_type="case_assigned",
            is_read=False,
        )
    )
    db.commit()
    db.close()

    _login(test_client, "accounts@example.com")
    result = test_client.get("/api/v1/notifications")
    assert result.status_code == 200
    assert result.json() == []


def test_authenticated_websocket_receives_only_own_notification(test_client):
    db = _test_db(test_client)
    student = _create_user(db, "Socket Student", "socket@example.com")
    other = _create_user(db, "Other Student", "socket-other@example.com")
    student_id = student.id
    other_id = other.id
    db.close()

    _login(test_client, "socket@example.com")
    with test_client.websocket_connect("/ws/notifications"):
        db = _test_db(test_client)
        created = notifications.create_notification(
            db,
            student_id,
            "Live update",
            "A notification was delivered live.",
            "case_status",
            commit=True,
        )
        db.close()
        assert created.user_id == student_id

    db = _test_db(test_client)
    persisted = (
        db.query(models.Notification)
        .filter(models.Notification.user_id == student_id)
        .one()
    )
    assert persisted.is_read is False
    assert (
        db.query(models.Notification)
        .filter(models.Notification.user_id == other_id)
        .count()
        == 0
    )
    db.close()


def test_multiple_websocket_connections_receive_notification(test_client):
    class MockWebSocket:
        def __init__(self):
            self.accepted = False
            self.events = []

        async def accept(self):
            self.accepted = True

        async def send_json(self, payload):
            self.events.append(payload)

    async def run():
        manager = notifications.ConnectionManager()
        first = MockWebSocket()
        second = MockWebSocket()
        await manager.connect(101, first)
        await manager.connect(101, second)
        await manager.send_personal_notification(
            101,
            {"id": 1, "title": "Both should receive"},
        )
        await manager.send_personal_notification(
            202,
            {"id": 2, "title": "Wrong recipient"},
        )
        assert first.accepted and second.accepted
        assert len(first.events) == 1
        assert len(second.events) == 1
        assert first.events[0]["notification"]["title"] == (
            "Both should receive"
        )
        manager.disconnect(101, first)
        assert len(manager.active.get(101, set())) == 1
        manager.disconnect(101, second)
        assert 101 not in manager.active

    asyncio.run(run())


def test_unauthenticated_websocket_is_rejected(test_client):
    with pytest.raises(Exception):
        test_client.websocket_connect("/ws/notifications").__enter__()


def test_scheduler_loop_logs_errors_and_continues(monkeypatch):
    calls = {"generation": 0, "sleep": 0}

    class StopLoop(Exception):
        pass

    async def fake_to_thread(_function):
        calls["generation"] += 1
        if calls["generation"] == 1:
            raise RuntimeError("scheduled generation failure")
        return 0

    async def fake_sleep(_seconds):
        calls["sleep"] += 1
        if calls["sleep"] == 2:
            raise StopLoop()

    monkeypatch.delenv("MINDBRIDGE_TESTING", raising=False)
    monkeypatch.setattr(notifications.asyncio, "to_thread", fake_to_thread)
    monkeypatch.setattr(notifications.asyncio, "sleep", fake_sleep)

    with pytest.raises(StopLoop):
        asyncio.run(notifications.deadline_reminder_loop())

    assert calls["generation"] == 2
    assert calls["sleep"] == 2


def test_fastapi_scheduler_starts_and_shuts_down(monkeypatch):
    import main

    async def fake_reminder_loop():
        await asyncio.sleep(3600)

    monkeypatch.delenv("MINDBRIDGE_TESTING", raising=False)
    monkeypatch.setattr(main, "deadline_reminder_loop", fake_reminder_loop)

    async def run():
        await main.start_notification_reminders()
        task = main._deadline_reminder_task
        assert task is not None
        assert not task.done()
        await main.stop_notification_reminders()
        assert main._deadline_reminder_task is None

    asyncio.run(run())


def test_due_reminders_are_persisted_once(test_client, monkeypatch):
    db = _test_db(test_client)
    student = _create_user(db, "Deadline Student", "deadline@example.com")
    staff = _create_user(
        db,
        "Deadline Staff",
        "deadline-staff@example.com",
        role="department_staff",
        department="Counselling",
    )
    case = models.Case(
        student_id=student.id,
        category="academic",
        title="Deadline case",
        description="A private case description.",
        status="in_progress",
    )
    db.add(case)
    db.flush()
    institution_timezone = timezone(timedelta(hours=5, minutes=30))
    due_date = datetime.now(institution_timezone).date() + timedelta(days=1)
    task = models.DepartmentTask(
        case_id=case.id,
        department="Counselling",
        assigned_by_user_id=staff.id,
        title="Private task title",
        instructions="Private instructions.",
        due_date=due_date,
        status="assigned",
        assigned_staff_id=staff.id,
    )
    db.add(task)
    db.commit()
    case_id = case.id
    db.close()

    monkeypatch.delenv("MINDBRIDGE_TESTING", raising=False)
    monkeypatch.setattr(
        notifications,
        "SessionLocal",
        lambda: _test_db(test_client),
    )

    assert notifications.generate_due_reminders() == 2
    assert notifications.generate_due_reminders() == 0

    db = _test_db(test_client)
    count = (
        db.query(models.Notification)
        .filter(
            models.Notification.notification_type == "deadline",
            models.Notification.title.like("Task deadline approaching%"),
        )
        .count()
    )
    db.close()
    assert count == 2


def test_concurrent_due_reminder_generators_create_no_duplicates(
    test_client,
    monkeypatch,
):
    database_file = tempfile.NamedTemporaryFile(
        suffix=".sqlite",
        delete=False,
    )
    database_file.close()
    engine = create_engine(
        f"sqlite:///{database_file.name}",
        connect_args={"check_same_thread": False},
    )
    models.Base.metadata.create_all(engine)
    ConcurrentSession = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )
    db = ConcurrentSession()
    try:
        student = models.User(
            name="Concurrent Deadline Student",
            email="concurrent-deadline@example.com",
            password_hash="test",
            role="student",
        )
        staff = models.User(
            name="Concurrent Deadline Staff",
            email="concurrent-deadline-staff@example.com",
            password_hash="test",
            role="department_staff",
            department="Counselling",
        )
        db.add_all([student, staff])
        db.flush()
        case = models.Case(
            student_id=student.id,
            category="academic",
            title="Concurrent deadline case",
            description="A private case description.",
            status="in_progress",
        )
        db.add(case)
        db.flush()
        institution_timezone = timezone(timedelta(hours=5, minutes=30))
        due_date = datetime.now(institution_timezone).date() + timedelta(days=1)
        task = models.DepartmentTask(
            case_id=case.id,
            department="Counselling",
            assigned_by_user_id=staff.id,
            title="Concurrent private task",
            instructions="Private instructions.",
            due_date=due_date,
            status="assigned",
            assigned_staff_id=staff.id,
        )
        db.add(task)
        db.commit()
        case_id = case.id
    finally:
        db.close()

    monkeypatch.delenv("MINDBRIDGE_TESTING", raising=False)
    monkeypatch.setattr(
        notifications,
        "SessionLocal",
        ConcurrentSession,
    )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda _: notifications.generate_due_reminders(),
                range(2),
            )
        )

    db = ConcurrentSession()
    deadlines = (
        db.query(models.Notification)
        .filter(
            models.Notification.notification_type == "deadline",
            models.Notification.case_id == case_id,
        )
        .all()
    )
    db.close()
    engine.dispose()
    os.unlink(database_file.name)

    assert sum(results) in (0, 2)
    assert len(deadlines) == 2
    assert len({item.deadline_key for item in deadlines}) == 2
    assert all(item.deadline_date == due_date for item in deadlines)


def test_submission_and_status_updates_create_student_notifications(test_client):
    db = _test_db(test_client)
    student = _create_user(
        db,
        "Lifecycle Student",
        "lifecycle-student@example.com",
    )
    student_id = student.id
    coordinator = _create_user(
        db,
        "Lifecycle Coordinator",
        "lifecycle-coordinator@example.com",
        role="coordinator",
    )
    db.close()

    login = _login(test_client, "lifecycle-student@example.com")
    csrf = login.json()["csrf_token"]
    case_response = test_client.post(
        "/api/v1/cases",
        json={
            "category": "academic",
            "title": "Lifecycle notification case",
            "description": "This is a sufficiently private case description.",
            "identity_mode": "identified",
            "department_consent_level": "anonymous",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert case_response.status_code == 201

    db = _test_db(test_client)
    case = (
        db.query(models.Case)
        .filter(models.Case.student_id == student_id)
        .one()
    )
    case.assigned_coordinator_id = coordinator.id
    db.commit()
    case_id = case.id
    db.close()

    login = _login(test_client, "lifecycle-coordinator@example.com")
    coordinator_csrf = login.json()["csrf_token"]
    status_response = test_client.patch(
        f"/api/v1/coordinator/cases/{case_id}/status",
        json={"status": "in_review"},
        headers={"X-CSRF-Token": coordinator_csrf},
    )
    assert status_response.status_code == 200

    db = _test_db(test_client)
    notifications_for_student = (
        db.query(models.Notification)
        .filter(models.Notification.user_id == student_id)
        .all()
    )
    db.close()
    assert {
        notification.notification_type
        for notification in notifications_for_student
    } >= {"case_submitted", "case_status"}


def test_coordinator_follow_up_creates_student_notification(test_client):
    db = _test_db(test_client)
    student = _create_user(
        db,
        "Follow-up Student",
        "follow-up-student@example.com",
    )
    coordinator = _create_user(
        db,
        "Follow-up Coordinator",
        "follow-up-coordinator@example.com",
        role="coordinator",
    )
    case = models.Case(
        student_id=student.id,
        assigned_coordinator_id=coordinator.id,
        category="academic",
        title="Follow-up case",
        description="Private follow-up description.",
        status="in_review",
    )
    db.add(case)
    db.commit()
    case_id = case.id
    student_id = student.id
    db.close()

    login = _login(test_client, "follow-up-coordinator@example.com")
    response = test_client.post(
        f"/api/v1/coordinator/cases/{case_id}/updates",
        json={
            "title": "Next step",
            "message": "A progress update was recorded.",
        },
        headers={"X-CSRF-Token": login.json()["csrf_token"]},
    )
    assert response.status_code == 201

    db = _test_db(test_client)
    notification = (
        db.query(models.Notification)
        .filter(
            models.Notification.notification_type == "case_follow_up",
            models.Notification.case_id == case_id,
        )
        .one()
    )
    assert notification.user_id == student_id
    assert "private" not in notification.message.lower()
    db.close()


def test_priority_audit_notifications_are_scoped_and_idempotent(test_client):
    db = _test_db(test_client)
    student = _create_user(db, "Priority Student", "priority-student@example.com")
    admin = _create_user(
        db, "Priority Admin", "priority-admin@example.com", role="admin"
    )
    coordinator = _create_user(
        db,
        "Priority Coordinator",
        "priority-coordinator@example.com",
        role="coordinator",
    )
    department_staff = _create_user(
        db,
        "Priority Department Staff",
        "priority-department@example.com",
        role="department_staff",
        department="Counselling",
    )
    case = _create_priority_case(db, student, coordinator)
    high_audit = _add_priority_audit(db, case)

    notifications.notify_priority_audit_events(db, [high_audit])
    notifications.notify_priority_audit_events(db, [high_audit])

    high_events = (
        db.query(models.Notification)
        .filter(
            models.Notification.case_id == case.id,
            models.Notification.notification_type
            == notifications.CASE_PRIORITY_UPGRADED,
        )
        .all()
    )
    assert [item.user_id for item in high_events] == [coordinator.id]
    assert "sensitive case description" not in high_events[0].message.lower()

    case.priority_level = "critical"
    critical_audit = _add_priority_audit(
        db,
        case,
        previous_level="high",
        new_level="critical",
    )
    notifications.notify_priority_audit_events(db, [critical_audit])
    notifications.notify_priority_audit_events(db, [critical_audit])

    critical_upgrade_events = (
        db.query(models.Notification)
        .filter(
            models.Notification.case_id == case.id,
            models.Notification.notification_type
            == notifications.CASE_PRIORITY_UPGRADED,
        )
        .all()
    )
    assert {item.user_id for item in critical_upgrade_events} == {
        admin.id,
        coordinator.id,
    }
    assert len(critical_upgrade_events) == 3
    assert all(
        item.user_id not in {student.id, department_staff.id}
        for item in critical_upgrade_events
    )
    assert len({item.event_key for item in critical_upgrade_events}) == 3
    db.close()


def test_new_critical_and_urgent_audits_use_distinct_event_types(test_client):
    db = _test_db(test_client)
    student = _create_user(db, "Event Student", "event-student@example.com")
    admin = _create_user(db, "Event Admin", "event-admin@example.com", role="admin")
    coordinator = _create_user(
        db,
        "Event Coordinator",
        "event-coordinator@example.com",
        role="coordinator",
    )
    case = _create_priority_case(
        db,
        student,
        coordinator,
        priority_level="critical",
    )
    created_audit = _add_priority_audit(
        db,
        case,
        previous_level="low",
        new_level="critical",
        reason="case_created",
    )
    notifications.notify_priority_audit_events(db, [created_audit])

    case.urgent_escalated_at = datetime.now(timezone.utc)
    urgent_audit = _add_priority_audit(
        db,
        case,
        event_type="urgent_escalation_triggered",
        previous_level="critical",
        new_level="critical",
    )
    notifications.notify_priority_audit_events(db, [urgent_audit])

    event_rows = (
        db.query(models.Notification)
        .filter(models.Notification.case_id == case.id)
        .all()
    )
    assert {
        (item.notification_type, item.user_id)
        for item in event_rows
    } == {
        (notifications.CASE_PRIORITY_CRITICAL, admin.id),
        (notifications.CASE_PRIORITY_CRITICAL, coordinator.id),
        (notifications.CASE_URGENT_ESCALATION, admin.id),
        (notifications.CASE_URGENT_ESCALATION, coordinator.id),
    }
    db.close()


def test_admin_priority_override_dispatches_once_after_commit(test_client):
    db = _test_db(test_client)
    student = _create_user(db, "Override Student", "override-student@example.com")
    admin = _create_user(
        db, "Override Admin", "override-admin@example.com", role="admin"
    )
    coordinator = _create_user(
        db,
        "Override Coordinator",
        "override-coordinator@example.com",
        role="coordinator",
    )
    case = _create_priority_case(db, student, coordinator)
    case_id = case.id
    admin_id = admin.id
    coordinator_id = coordinator.id
    db.close()

    login = _login(test_client, "override-admin@example.com")
    headers = {"X-CSRF-Token": login.json()["csrf_token"]}
    payload = {"priority_level": "critical", "reason": "Human review"}
    response = test_client.patch(
        f"/api/v1/admin/cases/{case_id}/priority",
        json=payload,
        headers=headers,
    )
    assert response.status_code == 200
    repeated = test_client.patch(
        f"/api/v1/admin/cases/{case_id}/priority",
        json=payload,
        headers=headers,
    )
    assert repeated.status_code == 200

    db = _test_db(test_client)
    events = (
        db.query(models.Notification)
        .filter(
            models.Notification.case_id == case_id,
            models.Notification.notification_type
            == notifications.CASE_PRIORITY_UPGRADED,
        )
        .all()
    )
    assert {item.user_id for item in events} == {admin_id, coordinator_id}
    assert len(events) == 2
    db.close()


def test_scheduled_priority_upgrade_notifies_only_on_transition(
    test_client,
    monkeypatch,
):
    db = _test_db(test_client)
    student = _create_user(db, "Scheduled Student", "scheduled-student@example.com")
    admin = _create_user(
        db, "Scheduled Admin", "scheduled-admin@example.com", role="admin"
    )
    coordinator = _create_user(
        db,
        "Scheduled Coordinator",
        "scheduled-coordinator@example.com",
        role="coordinator",
    )
    case = _create_priority_case(db, student, coordinator)
    case.severity = "critical"
    case.urgency = "immediate"
    case.created_at = datetime.now(timezone.utc) - timedelta(days=16)
    case_id = case.id
    admin_id = admin.id
    coordinator_id = coordinator.id
    db.commit()
    db.close()

    monkeypatch.setattr(
        priority_service,
        "SessionLocal",
        lambda: _test_db(test_client),
    )
    assert priority_service.run_priority_recalculation() == 1
    assert priority_service.run_priority_recalculation() == 0

    db = _test_db(test_client)
    events = (
        db.query(models.Notification)
        .filter(
            models.Notification.case_id == case_id,
            models.Notification.notification_type
            == notifications.CASE_PRIORITY_UPGRADED,
        )
        .all()
    )
    assert {item.user_id for item in events} == {admin_id, coordinator_id}
    assert len(events) == 2
    db.close()


def test_priority_event_persists_when_websocket_delivery_fails(
    test_client,
    monkeypatch,
):
    db = _test_db(test_client)
    student = _create_user(db, "Failure Student", "failure-student@example.com")
    admin = _create_user(
        db, "Failure Admin", "failure-admin@example.com", role="admin"
    )
    case = _create_priority_case(
        db,
        student,
        priority_level="critical",
    )
    case_id = case.id
    admin_id = admin.id
    audit = _add_priority_audit(
        db,
        case,
        previous_level="low",
        new_level="critical",
        reason="case_created",
    )

    def fail_delivery(*_args):
        raise RuntimeError("socket unavailable")

    monkeypatch.setattr(
        notifications.connection_manager,
        "send_personal_notification_sync",
        fail_delivery,
    )
    assert notifications.notify_priority_audit_events(db, [audit]) == 1
    persisted = (
        db.query(models.Notification)
        .filter(
            models.Notification.user_id == admin_id,
            models.Notification.case_id == case_id,
            models.Notification.notification_type
            == notifications.CASE_PRIORITY_CRITICAL,
        )
        .one()
    )
    assert persisted.event_key
    assert persisted.is_read is False
    db.close()


def test_critical_reminders_are_idempotent_and_skip_inactive_cases(
    test_client,
    monkeypatch,
):
    monkeypatch.setenv("MINDBRIDGE_CRITICAL_REMINDER_INTERVAL_HOURS", "24")
    db = _test_db(test_client)
    student = _create_user(db, "Reminder Student", "reminder-student@example.com")
    admin = _create_user(
        db, "Reminder Admin", "reminder-admin@example.com", role="admin"
    )
    coordinator = _create_user(
        db,
        "Reminder Coordinator",
        "reminder-coordinator@example.com",
        role="coordinator",
    )
    active_case = _create_priority_case(
        db,
        student,
        coordinator,
        priority_level="critical",
    )
    closed_case = _create_priority_case(
        db,
        student,
        coordinator,
        priority_level="critical",
        status="closed",
    )
    acknowledged_case = _create_priority_case(
        db,
        student,
        coordinator,
        priority_level="critical",
    )
    acknowledged_case.urgent_escalated_at = datetime.now(timezone.utc)
    acknowledged_case.urgent_acknowledged_at = datetime.now(timezone.utc)
    db.commit()

    active_alerts = [
        notifications.create_notification(
            db,
            recipient_id,
            "Critical case",
            "Review the case.",
            notifications.CASE_PRIORITY_CRITICAL,
            active_case.id,
        )
        for recipient_id in (admin.id, coordinator.id)
    ]
    notifications.create_notification(
        db,
        admin.id,
        "Closed critical case",
        "Review the case.",
        notifications.CASE_PRIORITY_CRITICAL,
        closed_case.id,
    )
    notifications.create_notification(
        db,
        admin.id,
        "Acknowledged escalation",
        "Review the case.",
        notifications.CASE_URGENT_ESCALATION,
        acknowledged_case.id,
    )

    later = max(item.created_at for item in active_alerts) + timedelta(hours=25)
    assert notifications.generate_priority_reminders(db, now=later) == 2
    assert notifications.generate_priority_reminders(db, now=later) == 0

    active_alerts[1].is_read = True
    db.commit()
    assert (
        notifications.generate_priority_reminders(
            db,
            now=later + timedelta(hours=24),
        )
        == 1
    )
    reminder_rows = (
        db.query(models.Notification)
        .filter(
            models.Notification.notification_type
            == notifications.CASE_PRIORITY_REMINDER
        )
        .all()
    )
    assert len(reminder_rows) == 3
    assert {item.case_id for item in reminder_rows} == {active_case.id}
    db.close()


def test_notification_event_key_migration_preserves_existing_rows():
    migration_file = (
        Path(__file__).parent
        / "alembic"
        / "versions"
        / "d31af5e9c2a8_add_notification_event_keys.py"
    )
    spec = spec_from_file_location(
        "notification_event_key_migration",
        migration_file,
    )
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = create_engine("sqlite://")
    metadata = sa.MetaData()
    notifications_table = sa.Table(
        "notifications",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(150), nullable=False),
    )
    metadata.create_all(engine)

    with engine.begin() as connection:
        connection.execute(
            notifications_table.insert().values(
                id=1,
                title="Existing notification",
            )
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

        assert tuple(
            connection.execute(
                sa.text(
                    "SELECT title, event_key FROM notifications WHERE id = 1"
                )
            ).one()
        ) == ("Existing notification", None)
        connection.execute(
            sa.text(
                "INSERT INTO notifications (id, title, event_key) "
                "VALUES (2, 'First keyed event', 'event-1')"
            )
        )
        with pytest.raises(sa.exc.IntegrityError):
            connection.execute(
                sa.text(
                    "INSERT INTO notifications (id, title, event_key) "
                    "VALUES (3, 'Duplicate keyed event', 'event-1')"
                )
            )

        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()
        assert connection.execute(
            sa.text("SELECT title FROM notifications WHERE id = 1")
        ).scalar_one() == "Existing notification"

    engine.dispose()


def test_priority_notification_uses_existing_websocket_delivery(
    test_client,
    monkeypatch,
):
    db = _test_db(test_client)
    student = _create_user(db, "Live Student", "priority-live-student@example.com")
    admin = _create_user(
        db, "Live Admin", "priority-live-admin@example.com", role="admin"
    )
    case = _create_priority_case(
        db,
        student,
        priority_level="critical",
    )
    audit = _add_priority_audit(
        db,
        case,
        previous_level="low",
        new_level="critical",
        reason="case_created",
    )
    admin_id = admin.id
    case_id = case.id
    db.close()

    pushed = []
    monkeypatch.setattr(
        notifications.connection_manager,
        "send_personal_notification_sync",
        lambda recipient_id, payload: pushed.append((recipient_id, payload)),
    )
    db = _test_db(test_client)
    notifications.notify_priority_audit_events(db, [audit])
    db.close()

    assert len(pushed) == 1
    recipient_id, payload = pushed[0]
    assert recipient_id == admin_id
    assert payload["notification_type"] == (
        notifications.CASE_PRIORITY_CRITICAL
    )
    assert payload["case_id"] == case_id
    assert payload["user_id"] == admin_id


def test_case_closure_notifies_responsible_staff(test_client):
    db = _test_db(test_client)
    student = _create_user(db, "Resolved Student", "resolved-student@example.com")
    admin = _create_user(
        db, "Resolved Admin", "resolved-admin@example.com", role="admin"
    )
    coordinator = _create_user(
        db,
        "Resolved Coordinator",
        "resolved-coordinator@example.com",
        role="coordinator",
    )
    case = _create_priority_case(
        db,
        student,
        coordinator,
        status="in_review",
    )
    case_id = case.id
    admin_id = admin.id
    coordinator_id = coordinator.id
    db.close()

    login = _login(test_client, "resolved-coordinator@example.com")
    response = test_client.patch(
        f"/api/v1/coordinator/cases/{case_id}/status",
        json={
            "status": "closed",
            "closure_outcome": "Support plan completed.",
        },
        headers={"X-CSRF-Token": login.json()["csrf_token"]},
    )
    assert response.status_code == 200

    db = _test_db(test_client)
    resolved_events = (
        db.query(models.Notification)
        .filter(
            models.Notification.case_id == case_id,
            models.Notification.notification_type == notifications.CASE_RESOLVED,
        )
        .all()
    )
    assert {item.user_id for item in resolved_events} == {
        admin_id,
        coordinator_id,
    }
    assert all("Support plan completed" not in item.message for item in resolved_events)
    db.close()
