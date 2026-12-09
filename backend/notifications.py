import asyncio
import hashlib
import logging
import os
from datetime import date, datetime, timedelta, timezone
from typing import Iterable

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

import models
from auth.dependencies import get_current_user, get_db, get_user_for_session_token
from auth.sessions import SESSION_COOKIE_NAME
from database import SessionLocal


logger = logging.getLogger(__name__)
router = APIRouter()


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    case_id: int | None = None
    title: str
    message: str
    notification_type: str
    is_read: bool
    created_at: datetime
    read_at: datetime | None = None


class UnreadCountResponse(BaseModel):
    unread: int


class MarkReadResponse(BaseModel):
    id: int
    is_read: bool
    read_at: datetime | None = None


DEFAULT_FRONTEND_ORIGINS = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
}
configured_origins = os.getenv("FRONTEND_ORIGINS")
FRONTEND_ORIGINS = (
    {
        origin.strip().rstrip("/")
        for origin in configured_origins.split(",")
        if origin.strip()
    }
    if configured_origins is not None
    else DEFAULT_FRONTEND_ORIGINS
)


def notification_to_dict(notification: models.Notification) -> dict:
    return {
        "id": notification.id,
        "user_id": notification.user_id,
        "case_id": notification.case_id,
        "title": notification.title,
        "message": notification.message,
        "notification_type": notification.notification_type,
        "is_read": notification.is_read,
        "created_at": notification.created_at,
        "read_at": notification.read_at,
    }


class ConnectionManager:
    def __init__(self) -> None:
        self.active: dict[int, set[WebSocket]] = {}
        self.loops: dict[int, asyncio.AbstractEventLoop] = {}

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        loop = asyncio.get_running_loop()
        self.active.setdefault(user_id, set()).add(websocket)
        self.loops[id(websocket)] = loop

    def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        connections = self.active.get(user_id)
        if connections is not None:
            connections.discard(websocket)
            if not connections:
                del self.active[user_id]
        self.loops.pop(id(websocket), None)

    async def send_personal_notification(
        self,
        user_id: int,
        notification: dict,
    ) -> None:
        for websocket in list(self.active.get(user_id, set())):
            try:
                await websocket.send_json(
                    {
                        "type": "notification",
                        "notification": notification,
                    }
                )
            except (WebSocketDisconnect, RuntimeError):
                self.disconnect(user_id, websocket)

    def send_personal_notification_sync(
        self,
        user_id: int,
        notification: dict,
    ) -> None:
        connections = list(self.active.get(user_id, set()))
        for websocket in connections:
            loop = self.loops.get(id(websocket))
            if loop is not None and not loop.is_closed():
                future = asyncio.run_coroutine_threadsafe(
                    self.send_personal_notification(user_id, notification),
                    loop,
                )
                try:
                    future.result(timeout=2)
                except Exception:
                    logger.exception(
                        "Could not deliver WebSocket notification to user %s.",
                        user_id,
                    )


connection_manager = ConnectionManager()


def create_notification(
    db: Session,
    recipient_id: int,
    title: str,
    message: str,
    notification_type: str,
    case_id: int | None = None,
    *,
    commit: bool = True,
    deadline_date: date | None = None,
    deadline_key: str | None = None,
    event_key: str | None = None,
) -> models.Notification:
    recipient = (
        db.query(models.User)
        .filter(models.User.id == recipient_id)
        .first()
    )
    if recipient is None:
        raise ValueError("Notification recipient does not exist.")

    if case_id is not None:
        case = db.query(models.Case).filter(models.Case.id == case_id).first()
        if case is None:
            raise ValueError("Notification case does not exist.")

    notification = models.Notification(
        user_id=recipient_id,
        case_id=case_id,
        title=title.strip(),
        message=message.strip(),
        notification_type=notification_type.strip(),
        is_read=False,
        deadline_date=deadline_date,
        deadline_key=deadline_key,
        event_key=event_key,
    )
    db.add(notification)
    try:
        db.flush()
        db.refresh(notification)
        if commit:
            db.commit()
            db.refresh(notification)
            _deliver_persisted_notification(notification)
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Failed to persist notification for user %s",
            recipient_id,
        )
        raise
    return notification


def commit_and_deliver_notifications(
    db: Session,
    notifications: Iterable[models.Notification],
) -> None:
    notifications = list(notifications)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to commit notification transaction.")
        raise
    for notification in notifications:
        try:
            db.refresh(notification)
            _deliver_persisted_notification(notification)
        except Exception:
            logger.exception(
                "Persisted notification %s could not be delivered.",
                notification.id,
            )


def _deliver_persisted_notification(
    notification: models.Notification,
) -> None:
    try:
        connection_manager.send_personal_notification_sync(
            notification.user_id,
            notification_to_dict(notification),
        )
    except Exception:
        logger.exception(
            "Persisted notification %s could not be delivered.",
            notification.id,
        )


def notify_department_staff(
    db: Session,
    department: str,
    case_id: int,
    title: str,
    message: str,
    notification_type: str,
) -> list[models.Notification]:
    staff_users = (
        db.query(models.User)
        .filter(
            models.User.role == "department_staff",
            models.User.department == department,
        )
        .all()
    )
    notifications = []
    for staff_user in staff_users:
        notifications.append(
            create_notification(
                db,
                staff_user.id,
                title,
                message,
                notification_type,
                case_id,
                commit=False,
            )
        )
    return notifications


CASE_PRIORITY_CRITICAL = "CASE_PRIORITY_CRITICAL"
CASE_PRIORITY_UPGRADED = "CASE_PRIORITY_UPGRADED"
CASE_URGENT_ESCALATION = "CASE_URGENT_ESCALATION"
CASE_PRIORITY_REMINDER = "CASE_PRIORITY_REMINDER"
CASE_RESOLVED = "CASE_RESOLVED"

_PRIORITY_RANKS = {
    "low": 0,
    "medium": 1,
    "high": 2,
    "critical": 3,
}
_CRITICAL_ALERT_TYPES = (
    CASE_PRIORITY_CRITICAL,
    CASE_PRIORITY_UPGRADED,
    CASE_URGENT_ESCALATION,
)
_RESOLVED_CASE_STATUSES = ("resolved", "closed")


def _event_key(*parts: object) -> str:
    value = ":".join(str(part) for part in parts)
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _admin_and_coordinator_ids(
    db: Session,
    case: models.Case,
) -> set[int]:
    recipients = {
        row[0]
        for row in db.query(models.User.id)
        .filter(models.User.role == "admin")
        .all()
    }
    if case.assigned_coordinator_id is not None:
        coordinator_id = (
            db.query(models.User.id)
            .filter(
                models.User.id == case.assigned_coordinator_id,
                models.User.role == "coordinator",
            )
            .scalar()
        )
        if coordinator_id is not None:
            recipients.add(coordinator_id)
    return recipients


def _assigned_coordinator_id(
    db: Session,
    case: models.Case,
) -> int | None:
    if case.assigned_coordinator_id is None:
        return None
    return (
        db.query(models.User.id)
        .filter(
            models.User.id == case.assigned_coordinator_id,
            models.User.role == "coordinator",
        )
        .scalar()
    )


def create_idempotent_notification(
    db: Session,
    recipient_id: int,
    title: str,
    message: str,
    notification_type: str,
    case_id: int,
    event_key: str,
) -> tuple[models.Notification | None, bool]:
    existing = (
        db.query(models.Notification)
        .filter(models.Notification.event_key == event_key)
        .first()
    )
    if existing is not None:
        return existing, False

    try:
        notification = create_notification(
            db,
            recipient_id,
            title,
            message,
            notification_type,
            case_id,
            commit=False,
            event_key=event_key,
        )
        commit_and_deliver_notifications(db, [notification])
        return notification, True
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(models.Notification)
            .filter(models.Notification.event_key == event_key)
            .first()
        )
        if existing is not None:
            return existing, False
        raise


def notify_case_submitted(
    db: Session,
    case: models.Case,
) -> int:
    case_id = case.id
    student_id = case.student_id
    recipients = []
    if student_id is not None:
        recipients.append(
            (
                student_id,
                "Complaint submitted",
                "Your complaint was submitted successfully.",
            )
        )

    try:
        admin_ids = [
            row[0]
            for row in db.query(models.User.id)
            .filter(models.User.role == "admin")
            .all()
        ]
    except SQLAlchemyError:
        db.rollback()
        logger.exception(
            "Could not find administrators for submitted case %s.",
            case_id,
        )
        admin_ids = []

    recipients.extend(
        (
            admin_id,
            "New case submitted",
            (
                f"Case #{case_id} was submitted and is ready for staff review "
                "in your authorized workspace."
            ),
        )
        for admin_id in admin_ids
    )

    created = 0
    for recipient_id, title, message in recipients:
        event_key = _event_key("case-submitted", case_id, recipient_id)
        try:
            _, was_created = create_idempotent_notification(
                db,
                recipient_id,
                title,
                message,
                "case_submitted",
                case_id,
                event_key,
            )
            created += int(was_created)
        except Exception:
            db.rollback()
            logger.exception(
                "Could not persist case-submission notification for case %s "
                "and user %s.",
                case_id,
                recipient_id,
            )
    return created


def _notify_priority_recipients(
    db: Session,
    case: models.Case,
    notification_type: str,
    occurrence_key: str,
    recipient_ids: Iterable[int],
) -> int:
    event_details = {
        CASE_PRIORITY_CRITICAL: (
            "Critical case needs review",
            f"Case #{case.id} is critical. Review it in your authorized workspace.",
        ),
        CASE_PRIORITY_UPGRADED: (
            f"Case priority increased to {case.priority_level}",
            (
                f"Case #{case.id} was upgraded to {case.priority_level}. "
                "Review it in your authorized workspace."
            ),
        ),
        CASE_URGENT_ESCALATION: (
            "Urgent safety escalation",
            (
                f"An urgent safety escalation was recorded for Case #{case.id}. "
                "Review it immediately in your authorized workspace."
            ),
        ),
        CASE_PRIORITY_REMINDER: (
            "Critical case awaiting review",
            (
                f"Case #{case.id} remains critical and its priority alert is "
                "unread. Review it in your authorized workspace."
            ),
        ),
        CASE_RESOLVED: (
            "Case resolved",
            f"Case #{case.id} was closed. Review it in your authorized workspace.",
        ),
    }
    title, message = event_details[notification_type]
    created = 0
    for recipient_id in sorted(set(recipient_ids)):
        key = _event_key(
            "case-event",
            occurrence_key,
            notification_type,
            recipient_id,
        )
        try:
            _, was_created = create_idempotent_notification(
                db,
                recipient_id,
                title,
                message,
                notification_type,
                case.id,
                key,
            )
            created += int(was_created)
        except Exception:
            db.rollback()
            logger.exception(
                "Could not persist %s notification for case %s and user %s.",
                notification_type,
                case.id,
                recipient_id,
            )
    return created


def _dispatch_priority_audit_events(
    db: Session,
    audit_events: Iterable[models.CasePriorityAudit],
) -> int:
    created = 0
    for audit in audit_events:
        case = (
            db.query(models.Case)
            .filter(models.Case.id == audit.case_id)
            .first()
        )
        if case is None:
            continue

        if audit.event_type == "urgent_escalation_triggered":
            if case.status not in _RESOLVED_CASE_STATUSES:
                created += _notify_priority_recipients(
                    db,
                    case,
                    CASE_URGENT_ESCALATION,
                    f"priority-audit:{audit.id}",
                    _admin_and_coordinator_ids(db, case),
                )
            continue

        if case.status in _RESOLVED_CASE_STATUSES:
            continue

        if (
            audit.reason == "case_created"
            and audit.new_level == "critical"
        ):
            created += _notify_priority_recipients(
                db,
                case,
                CASE_PRIORITY_CRITICAL,
                f"priority-audit:{audit.id}",
                _admin_and_coordinator_ids(db, case),
            )
            continue

        previous_rank = _PRIORITY_RANKS.get(audit.previous_level)
        new_rank = _PRIORITY_RANKS.get(audit.new_level)
        if (
            audit.event_type != "urgent_escalation"
            and previous_rank is not None
            and new_rank is not None
            and new_rank > previous_rank
            and audit.new_level in {"high", "critical"}
        ):
            recipients = (
                {_assigned_coordinator_id(db, case)}
                if audit.new_level == "high"
                else _admin_and_coordinator_ids(db, case)
            )
            recipients.discard(None)
            created += _notify_priority_recipients(
                db,
                case,
                CASE_PRIORITY_UPGRADED,
                f"priority-audit:{audit.id}",
                recipients,
            )
    return created


def notify_priority_audit_events(
    db: Session,
    audit_events: Iterable[models.CasePriorityAudit],
) -> int:
    try:
        return _dispatch_priority_audit_events(db, audit_events)
    except Exception:
        db.rollback()
        logger.exception("Could not dispatch priority audit notifications.")
        return 0


def notify_case_resolved(
    db: Session,
    case: models.Case,
) -> int:
    try:
        return _notify_priority_recipients(
            db,
            case,
            CASE_RESOLVED,
            f"case-resolution:{case.id}",
            _admin_and_coordinator_ids(db, case),
        )
    except Exception:
        db.rollback()
        logger.exception(
            "Could not dispatch resolved notification for case %s.",
            case.id,
        )
        return 0


def critical_reminder_interval() -> timedelta:
    raw_value = os.getenv("MINDBRIDGE_CRITICAL_REMINDER_INTERVAL_HOURS", "24")
    try:
        hours = int(raw_value)
    except ValueError as error:
        raise RuntimeError(
            "MINDBRIDGE_CRITICAL_REMINDER_INTERVAL_HOURS must be an integer."
        ) from error
    if hours < 1:
        raise RuntimeError(
            "MINDBRIDGE_CRITICAL_REMINDER_INTERVAL_HOURS must be at least 1."
        )
    return timedelta(hours=hours)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def generate_priority_reminders(
    db: Session | None = None,
    *,
    now: datetime | None = None,
) -> int:
    if db is None and os.getenv("MINDBRIDGE_TESTING") == "1":
        return 0

    interval = critical_reminder_interval()
    owns_session = db is None
    if db is None:
        db = SessionLocal()
    now = _as_utc(now or datetime.now(timezone.utc))
    interval_seconds = int(interval.total_seconds())
    created = 0
    try:
        cases = (
            db.query(models.Case)
            .filter(
                models.Case.priority_level == "critical",
                models.Case.status.notin_(_RESOLVED_CASE_STATUSES),
            )
            .all()
        )
        for case in cases:
            if (
                case.urgent_escalated_at is not None
                and case.urgent_acknowledged_at is not None
            ):
                continue
            for recipient_id in sorted(_admin_and_coordinator_ids(db, case)):
                latest_alert = (
                    db.query(models.Notification)
                    .filter(
                        models.Notification.case_id == case.id,
                        models.Notification.user_id == recipient_id,
                        models.Notification.notification_type.in_(
                            _CRITICAL_ALERT_TYPES
                        ),
                        models.Notification.is_read.is_(False),
                    )
                    .order_by(
                        models.Notification.created_at.desc(),
                        models.Notification.id.desc(),
                    )
                    .first()
                )
                if latest_alert is None:
                    continue
                elapsed = (
                    now - _as_utc(latest_alert.created_at)
                ).total_seconds()
                if elapsed < interval_seconds:
                    continue
                interval_number = int(elapsed // interval_seconds)
                created += _notify_priority_recipients(
                    db,
                    case,
                    CASE_PRIORITY_REMINDER,
                    (
                        f"priority-reminder:{case.id}:{recipient_id}:"
                        f"{latest_alert.id}:{interval_number}"
                    ),
                    {recipient_id},
                )
        return created
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to generate critical priority reminders.")
        raise
    finally:
        if owns_session:
            db.close()


def _current_user(
    db: Session = Depends(get_db),
    current_user: models.User = None,
) -> models.User:
    if current_user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return current_user


@router.get("/api/v1/notifications", response_model=list[NotificationResponse])
def get_notifications(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    notifications = (
        db.query(models.Notification)
        .filter(models.Notification.user_id == current_user.id)
        .order_by(
            models.Notification.created_at.desc(),
            models.Notification.id.desc(),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [notification_to_dict(notification) for notification in notifications]


@router.get(
    "/api/v1/notifications/unread-count",
    response_model=UnreadCountResponse,
)
def get_unread_count(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    unread = (
        db.query(func.count(models.Notification.id))
        .filter(
            models.Notification.user_id == current_user.id,
            models.Notification.is_read.is_(False),
        )
        .scalar()
        or 0
    )
    return {"unread": unread}


@router.patch(
    "/api/v1/notifications/read-all",
    response_model=dict,
)
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    now = datetime.now(timezone.utc)
    updated = (
        db.query(models.Notification)
        .filter(
            models.Notification.user_id == current_user.id,
            models.Notification.is_read.is_(False),
        )
        .update(
            {
                "is_read": True,
                "read_at": now,
            },
            synchronize_session=False,
        )
    )
    db.commit()
    return {"updated": updated}


@router.patch(
    "/api/v1/notifications/{notification_id}/read",
    response_model=MarkReadResponse,
)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    notification = (
        db.query(models.Notification)
        .filter(
            models.Notification.id == notification_id,
            models.Notification.user_id == current_user.id,
        )
        .first()
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(notification)
    return {
        "id": notification.id,
        "is_read": notification.is_read,
        "read_at": notification.read_at,
    }


@router.delete("/api/v1/notifications/{notification_id}", status_code=204)
def delete_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    notification = (
        db.query(models.Notification)
        .filter(
            models.Notification.id == notification_id,
            models.Notification.user_id == current_user.id,
        )
        .first()
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    db.delete(notification)
    db.commit()
    return None


def authenticate_websocket(websocket: WebSocket, db: Session) -> models.User:
    token = websocket.cookies.get(SESSION_COOKIE_NAME)
    return get_user_for_session_token(db, token)


def is_allowed_websocket_origin(websocket: WebSocket) -> bool:
    origin = websocket.headers.get("origin")
    return origin is None or origin.rstrip("/") in FRONTEND_ORIGINS


@router.websocket("/ws/notifications")
@router.websocket("/api/v1/notifications/ws")
async def notifications_websocket(
    websocket: WebSocket,
    db: Session = Depends(get_db),
) -> None:
    if not is_allowed_websocket_origin(websocket):
        await websocket.close(code=1008)
        return

    try:
        user = authenticate_websocket(websocket, db)
        await connection_manager.connect(user.id, websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        except RuntimeError:
            pass
        finally:
            connection_manager.disconnect(user.id, websocket)
    except HTTPException as error:
        await websocket.close(
            code=1008,
            reason=str(error.detail),
        )
    except Exception:
        logger.exception("Notification WebSocket connection failed.")
        await websocket.close(code=1011)


def generate_due_reminders() -> int:
    if os.getenv("MINDBRIDGE_TESTING") == "1":
        return 0

    db = SessionLocal()
    created: list[models.Notification] = []
    try:
        institution_timezone = timezone(timedelta(hours=5, minutes=30))
        today = datetime.now(institution_timezone).date()
        reminder_dates = {today + timedelta(days=1), today + timedelta(days=2)}
        tasks = (
            db.query(models.DepartmentTask)
            .filter(
                models.DepartmentTask.status.in_(("assigned", "in_progress")),
                models.DepartmentTask.due_date.in_(reminder_dates),
            )
            .all()
        )
        for task in tasks:
            recipients: set[int] = set()
            if task.assigned_staff_id is not None:
                recipients.add(task.assigned_staff_id)
            else:
                staff = (
                    db.query(models.User)
                    .filter(
                        models.User.role == "department_staff",
                        models.User.department == task.department,
                    )
                    .all()
                )
                recipients.update(staff_user.id for staff_user in staff)

            case = (
                db.query(models.Case)
                .filter(models.Case.id == task.case_id)
                .first()
            )
            if case is not None and case.student_id is not None:
                recipients.add(case.student_id)

            for recipient_id in recipients:
                reminder_title = (
                    f"Task deadline approaching · due "
                    f"{task.due_date.isoformat()}"
                )
                deadline_key = hashlib.sha256(
                    (
                        f"deadline:"
                        f"{recipient_id}:{task.case_id}:{task.due_date.isoformat()}"
                    ).encode("utf-8")
                ).hexdigest()
                existing = (
                    db.query(models.Notification.id)
                    .filter(
                        models.Notification.deadline_key == deadline_key,
                    )
                    .first()
                )
                if existing is not None:
                    continue
                notification = create_notification(
                    db,
                    recipient_id,
                    reminder_title,
                    "A support task is due in 1–2 days. Review it when convenient.",
                    "deadline",
                    task.case_id,
                    commit=False,
                    deadline_date=task.due_date,
                    deadline_key=deadline_key,
                )
                created.append(notification)

        if created:
            commit_and_deliver_notifications(db, created)
        else:
            db.rollback()
        return len(created)
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to generate deadline reminders.")
        return 0
    finally:
        db.close()


async def deadline_reminder_loop() -> None:
    if os.getenv("MINDBRIDGE_TESTING") == "1":
        return
    while True:
        try:
            await asyncio.to_thread(generate_all_reminders)
        except Exception:
            logger.exception(
                "Unexpected error while generating notifications."
            )
        await asyncio.sleep(60 * 60)


def generate_all_reminders() -> None:
    try:
        generate_due_reminders()
    except Exception:
        logger.exception(
            "Unexpected error while generating deadline reminders."
        )
    try:
        generate_priority_reminders()
    except Exception:
        logger.exception(
            "Unexpected error while generating critical priority reminders."
        )
