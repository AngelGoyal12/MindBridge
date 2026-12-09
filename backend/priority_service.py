"""Human-supervised case priority scoring and audit helpers."""

import logging
import os
import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, case as sql_case, func, or_
from sqlalchemy.orm import Session

from ai_service.priority_assessment import (
    CasePriorityPrediction,
    PriorityAssessmentUnavailable,
    predict_case_priority,
)
import models
from database import SessionLocal

logger = logging.getLogger(__name__)

INSTITUTION_TIMEZONE = timezone(timedelta(hours=5, minutes=30))
RESOLVED_STATUSES = frozenset({"resolved", "closed"})
PENDING_ASSESSMENT_STATUSES = frozenset(
    {"awaiting_ai", "awaiting_review"}
)


@dataclass(frozen=True)
class PriorityScoringConfig:
    severity_points: tuple[tuple[str, int], ...] = (
        ("low", 10),
        ("medium", 20),
        ("high", 30),
        ("critical", 40),
    )
    urgency_points: tuple[tuple[str, int], ...] = (
        ("routine", 0),
        ("soon", 8),
        ("urgent", 17),
        ("immediate", 25),
    )
    waiting_thresholds: tuple[tuple[int, int], ...] = (
        (2, 0),
        (7, 5),
        (14, 10),
    )
    waiting_max_points: int = 15
    deadline_thresholds: tuple[tuple[int, int], ...] = (
        (0, 8),
        (3, 6),
        (7, 3),
    )
    deadline_overdue_points: int = 10
    repeated_issue_points: int = 10
    priority_thresholds: tuple[tuple[int, str], ...] = (
        (80, "critical"),
        (60, "high"),
        (30, "medium"),
    )


DEFAULT_SCORING_CONFIG = PriorityScoringConfig()
PRIORITY_LEVELS = ("critical", "high", "medium", "low")


def _as_institution_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(INSTITUTION_TIMEZONE)


def score_priority(
    severity: str,
    urgency: str,
    created_at: datetime,
    deadline_date: date | None,
    *,
    repeated_unresolved: bool = False,
    now: datetime | None = None,
    config: PriorityScoringConfig = DEFAULT_SCORING_CONFIG,
) -> dict[str, int | str]:
    """Return bounded score components and its score-derived classification."""
    severity_points = dict(config.severity_points)
    urgency_points = dict(config.urgency_points)
    if severity == "unassessed" or severity not in severity_points:
        raise ValueError("Priority scoring requires an assessed severity.")
    if urgency not in urgency_points:
        raise ValueError("Priority scoring requires a recognized urgency.")

    current_time = _as_institution_datetime(now or datetime.now(timezone.utc))
    created_time = _as_institution_datetime(created_at)
    waiting_days = max(0, (current_time.date() - created_time.date()).days)

    severity_score = severity_points[severity]
    urgency_score = urgency_points[urgency]
    waiting_score = config.waiting_max_points
    for day_limit, points in config.waiting_thresholds:
        if waiting_days <= day_limit:
            waiting_score = points
            break

    deadline_score = 0
    if deadline_date is not None:
        days_to_deadline = (deadline_date - current_time.date()).days
        if days_to_deadline < 0:
            deadline_score = config.deadline_overdue_points
        else:
            for day_limit, points in config.deadline_thresholds:
                if days_to_deadline <= day_limit:
                    deadline_score = points
                    break

    repeated_score = (
        config.repeated_issue_points if repeated_unresolved else 0
    )
    score = max(0, min(
        100,
        severity_score
        + urgency_score
        + waiting_score
        + deadline_score
        + repeated_score,
    ))
    level = "low"
    for minimum, candidate in config.priority_thresholds:
        if score >= minimum:
            level = candidate
            break

    return {
        "score": score,
        "level": level,
        "severity_score": severity_score,
        "urgency_score": urgency_score,
        "waiting_score": waiting_score,
        "deadline_score": deadline_score,
        "repeated_issue_score": repeated_score,
        "waiting_days": waiting_days,
    }


def is_active_safety_escalation(case: models.Case) -> bool:
    return bool(
        case.urgent_escalated_at is not None
        and case.status not in RESOLVED_STATUSES
    )


def priority_response_fields(case: models.Case, *, now=None) -> dict:
    current_time = _as_institution_datetime(now or datetime.now(timezone.utc))
    created_time = _as_institution_datetime(case.created_at)
    waiting_days = max(0, (current_time.date() - created_time.date()).days)
    deadline_status = "none"
    if case.deadline_date is not None:
        days_remaining = (case.deadline_date - current_time.date()).days
        deadline_status = "overdue" if days_remaining < 0 else (
            "due_today" if days_remaining == 0 else "upcoming"
        )
    escalated = is_active_safety_escalation(case)
    unresolved = case.status not in RESOLVED_STATUSES
    has_manual_override = bool(
        case.priority_override and case.manual_priority
    )
    assessment_pending = bool(
        unresolved
        and not escalated
        and (
            case.severity == "unassessed"
            or case.priority_assessment_status
            in PENDING_ASSESSMENT_STATUSES
        )
    )
    needs_review = (
        assessment_pending
        and not has_manual_override
    )
    if escalated:
        priority_level = "critical"
        priority_source = "verified_safety"
    elif has_manual_override:
        priority_level = case.manual_priority
        priority_source = "manual_override"
    elif needs_review:
        priority_level = "awaiting_review"
        priority_source = "awaiting_review"
    else:
        priority_level = case.priority_level
        priority_source = case.priority_source

    assessment_status = case.priority_assessment_status
    if (
        assessment_pending
        and assessment_status not in PENDING_ASSESSMENT_STATUSES
    ):
        assessment_status = "awaiting_review"
    explanation = case.priority_explanation
    if assessment_pending and not explanation:
        explanation = (
            "Priority has not been assessed; staff review is required."
        )
    return {
        "severity": case.severity,
        "urgency": case.urgency,
        "deadline_date": case.deadline_date,
        "deadline_status": deadline_status,
        "waiting_days": waiting_days,
        "priority_score": (
            None
            if assessment_pending
            else case.priority_score
        ),
        "priority_level": priority_level,
        "priority_updated_at": case.priority_updated_at,
        "priority_assessment_status": assessment_status,
        "priority_source": priority_source,
        "priority_confidence": case.priority_confidence,
        "priority_explanation": explanation,
        "priority_assessed_at": case.priority_assessed_at,
        "priority_override": case.priority_override,
        "manual_priority": case.manual_priority,
        "urgent_escalated": escalated,
        "urgent_acknowledged": bool(
            escalated and case.urgent_acknowledged_at is not None
        ),
    }


def effective_priority_level_expression():
    active_safety_escalation = and_(
        models.Case.urgent_escalated_at.is_not(None),
        models.Case.status.notin_(tuple(RESOLVED_STATUSES)),
    )
    needs_review = and_(
        models.Case.status.notin_(tuple(RESOLVED_STATUSES)),
        models.Case.priority_override.is_(False),
        models.Case.urgent_escalated_at.is_(None),
        or_(
            models.Case.severity == "unassessed",
            models.Case.priority_assessment_status.in_(
                tuple(PENDING_ASSESSMENT_STATUSES)
            ),
        ),
    )
    return sql_case(
        (active_safety_escalation, "critical"),
        (needs_review, "awaiting_review"),
        else_=models.Case.priority_level,
    )


def _repeated_issue_count(db: Session, case: models.Case) -> int:
    if case.student_id is None:
        return 0
    return (
        db.query(func.count(models.Case.id))
        .filter(
            models.Case.id != case.id,
            models.Case.student_id == case.student_id,
            func.lower(models.Case.category) == case.category.lower(),
            models.Case.status.notin_(RESOLVED_STATUSES),
        )
        .scalar()
        or 0
    )


def _add_audit(
    db: Session,
    case: models.Case,
    *,
    event_type: str,
    previous_score: int | None,
    previous_level: str | None,
    actor_user_id: int | None,
    reason: str | None,
    previous_override_state: tuple[bool, str | None] | None = None,
) -> models.CasePriorityAudit:
    old_override, old_manual_priority = previous_override_state or (
        case.priority_override,
        case.manual_priority,
    )
    audit = models.CasePriorityAudit(
        case_id=case.id,
        actor_user_id=actor_user_id,
        event_type=event_type,
        previous_score=previous_score,
        new_score=case.priority_score,
        previous_level=previous_level,
        new_level=case.priority_level,
        previous_manual_priority=old_manual_priority,
        new_manual_priority=case.manual_priority,
        previous_override=old_override,
        new_override=case.priority_override,
        reason=reason,
    )
    db.add(audit)
    return audit


def recalculate_case_priority(
    db: Session,
    case: models.Case,
    *,
    actor_user_id: int | None = None,
    reason: str | None = None,
    now: datetime | None = None,
    repeated_unresolved: bool | None = None,
    event_type: str = "automatic",
    force_audit: bool = False,
    override_state_before: tuple[bool, str | None] | None = None,
    audit_events: list[models.CasePriorityAudit] | None = None,
) -> bool:
    previous_score = case.priority_score
    previous_level = case.priority_level
    previous_assessment_status = case.priority_assessment_status
    previous_source = case.priority_source
    old_override_state = override_state_before or (
        case.priority_override,
        case.manual_priority,
    )
    safety_escalation = is_active_safety_escalation(case)
    assessment_pending = (
        case.priority_assessment_status in PENDING_ASSESSMENT_STATUSES
        or case.severity == "unassessed"
    )
    if safety_escalation:
        case.priority_score = 100
        case.priority_level = "critical"
        case.priority_source = "verified_safety"
        case.priority = case.priority_level
    elif assessment_pending:
        case.priority_score = 0
        if (
            case.severity == "unassessed"
            and case.priority_assessment_status
            not in PENDING_ASSESSMENT_STATUSES
        ):
            case.priority_assessment_status = "awaiting_review"
            if not case.priority_explanation:
                case.priority_explanation = (
                    "Priority has not been assessed; staff review is required."
                )
        if case.priority_override and case.manual_priority:
            case.priority_level = case.manual_priority
            case.priority_source = "manual_override"
        else:
            case.priority_level = "awaiting_review"
            case.priority_source = "awaiting_review"
        case.priority = case.priority_level
    else:
        if repeated_unresolved is None:
            repeated_unresolved = _repeated_issue_count(db, case) > 0

        result = score_priority(
            case.severity,
            case.urgency,
            case.created_at,
            case.deadline_date,
            repeated_unresolved=repeated_unresolved,
            now=now,
        )
        case.priority_score = int(result["score"])
        if case.priority_override and case.manual_priority:
            case.priority_level = case.manual_priority
            case.priority_source = "manual_override"
        else:
            case.priority_level = str(result["level"])
            if case.priority_assessment_status == "ai_assessed":
                case.priority_source = "ai"
            elif case.priority_assessment_status == "staff_assessed":
                case.priority_source = "staff_assessed"
            else:
                case.priority_source = "legacy"
        case.priority = case.priority_level

    changed = (
        previous_score != case.priority_score
        or previous_level != case.priority_level
        or previous_assessment_status != case.priority_assessment_status
        or previous_source != case.priority_source
    )
    if changed or force_audit:
        case.priority_updated_at = now or datetime.now(timezone.utc)
        audit = _add_audit(
            db,
            case,
            event_type=event_type,
            previous_score=previous_score,
            previous_level=previous_level,
            actor_user_id=actor_user_id,
            reason=reason,
            previous_override_state=old_override_state,
        )
        if audit_events is not None:
            audit_events.append(audit)
    return changed


def priority_input_fingerprint(case: models.Case) -> str:
    relevant_input = {
        "title": (case.title or "").strip(),
        "description": (case.description or "").strip(),
        "category": (case.category or "").strip(),
        "ai_category": (case.ai_predicted_category or "").strip(),
    }
    return hashlib.sha256(
        json.dumps(
            relevant_input,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def priority_ai_min_confidence() -> float:
    raw_value = os.getenv("MINDBRIDGE_PRIORITY_AI_MIN_CONFIDENCE", "0.60")
    try:
        value = float(raw_value)
    except ValueError as error:
        raise RuntimeError(
            "MINDBRIDGE_PRIORITY_AI_MIN_CONFIDENCE must be numeric."
        ) from error
    if not 0 <= value <= 1:
        raise RuntimeError(
            "MINDBRIDGE_PRIORITY_AI_MIN_CONFIDENCE must be between 0 and 1."
        )
    return value


def _format_ai_assessment_explanation(
    prediction: CasePriorityPrediction,
) -> str:
    recommendation = (
        prediction.recommended_priority.replace("_", " ").title()
        if prediction.recommended_priority
        else "Awaiting review"
    )
    details = [
        "Assessment source: Groq.",
        f"AI-recommended priority: {recommendation}.",
    ]
    if prediction.severity_indicators:
        details.append(
            "Reported severity indicators: "
            + "; ".join(prediction.severity_indicators)
            + "."
        )
    if prediction.urgency_indicators:
        details.append(
            "Reported urgency indicators: "
            + "; ".join(prediction.urgency_indicators)
            + "."
        )
    details.append(prediction.explanation)
    return " ".join(details)


def assess_case_priority_with_ai(
    db: Session,
    case: models.Case,
    *,
    actor_user_id: int | None = None,
    reason: str,
    force: bool = False,
    audit_events: list[models.CasePriorityAudit] | None = None,
) -> bool:
    """Assess changed case text once; uncertain results remain staff-review items."""
    locked_case = (
        db.query(models.Case)
        .filter(models.Case.id == case.id)
        .with_for_update()
        .first()
    )
    if locked_case is None or locked_case.status in RESOLVED_STATUSES:
        return False

    fingerprint = priority_input_fingerprint(locked_case)
    if (
        not force
        and locked_case.priority_input_hash == fingerprint
        and locked_case.priority_assessment_status
        != "awaiting_ai"
    ):
        return False

    assessed_at = datetime.now(timezone.utc)

    try:
        prediction = predict_case_priority(
            title=str(locked_case.title),
            description=str(locked_case.description),
            category=str(locked_case.category),
            ai_category=(
                str(locked_case.ai_predicted_category)
                if locked_case.ai_predicted_category is not None
                else None
            ),
        )
    except PriorityAssessmentUnavailable as error:
        logger.error(
            "AI priority assessment failed for case %s; staff review is required (%s).",
            locked_case.id,
            type(error.__cause__ or error).__name__,
        )
        locked_case.priority_input_hash = fingerprint
        locked_case.priority_assessed_at = assessed_at
        locked_case.priority_confidence = None
        locked_case.priority_explanation = (
            "AI assessment unavailable; staff review is required."
        )
        if locked_case.priority_assessment_status != "staff_assessed":
            locked_case.priority_assessment_status = "awaiting_review"
        recalculate_case_priority(
            db,
            locked_case,
            actor_user_id=actor_user_id,
            reason=reason,
            now=assessed_at,
            event_type="ai_assessment_unavailable",
            force_audit=True,
            audit_events=audit_events,
        )
        db.add(
            models.CaseAIPriorityAssessment(
                case_id=locked_case.id,
                actor_user_id=actor_user_id,
                input_hash=fingerprint,
                assessment_status="unavailable",
                priority_score=locked_case.priority_score,
                priority_level=locked_case.priority_level,
                explanation=locked_case.priority_explanation,
                created_at=assessed_at,
            )
        )
        return True

    locked_case.priority_input_hash = fingerprint
    locked_case.priority_assessed_at = assessed_at
    locked_case.priority_confidence = prediction.confidence
    locked_case.priority_explanation = _format_ai_assessment_explanation(
        prediction
    )

    if prediction.assessment_status == "awaiting_review":
        if locked_case.priority_assessment_status != "staff_assessed":
            locked_case.priority_assessment_status = "awaiting_review"
        recalculate_case_priority(
            db,
            locked_case,
            actor_user_id=actor_user_id,
            reason=reason,
            now=assessed_at,
            event_type="ai_assessment_awaiting_review",
            force_audit=True,
            audit_events=audit_events,
        )
        assessment_status = "awaiting_review"
    elif prediction.confidence < priority_ai_min_confidence():
        if locked_case.priority_assessment_status != "staff_assessed":
            locked_case.priority_assessment_status = "awaiting_review"
        recalculate_case_priority(
            db,
            locked_case,
            actor_user_id=actor_user_id,
            reason=reason,
            now=assessed_at,
            event_type="ai_assessment_low_confidence",
            force_audit=True,
            audit_events=audit_events,
        )
        assessment_status = "low_confidence"
    else:
        if locked_case.priority_assessment_status != "staff_assessed":
            locked_case.severity = prediction.severity
            locked_case.urgency = prediction.urgency
            locked_case.priority_assessment_status = "ai_assessed"
        recalculate_case_priority(
            db,
            locked_case,
            actor_user_id=actor_user_id,
            reason=reason,
            now=assessed_at,
            event_type="ai_assessment",
            force_audit=True,
            audit_events=audit_events,
        )
        assessment_status = "assessed"

    db.add(
        models.CaseAIPriorityAssessment(
            case_id=locked_case.id,
            actor_user_id=actor_user_id,
            input_hash=fingerprint,
            assessment_status=assessment_status,
            severity=prediction.severity,
            urgency=prediction.urgency,
            priority_score=locked_case.priority_score,
            priority_level=locked_case.priority_level,
            confidence=prediction.confidence,
            explanation=locked_case.priority_explanation,
            created_at=assessed_at,
        )
    )
    return True


def recalculate_related_unresolved_cases(
    db: Session,
    case: models.Case,
    *,
    actor_user_id: int | None = None,
    reason: str | None = None,
    audit_events: list[models.CasePriorityAudit] | None = None,
) -> int:
    if case.student_id is None:
        return 0
    db.flush()
    related_cases = (
        db.query(models.Case)
        .filter(
            models.Case.student_id == case.student_id,
            func.lower(models.Case.category) == case.category.lower(),
            models.Case.status.notin_(RESOLVED_STATUSES),
        )
        .order_by(models.Case.id.asc())
        .all()
    )
    repeated = len(related_cases) > 1
    changed = 0
    for related_case in related_cases:
        if recalculate_case_priority(
            db,
            related_case,
            actor_user_id=actor_user_id,
            reason=reason,
            repeated_unresolved=repeated,
            audit_events=audit_events,
        ):
            changed += 1
    return changed


def set_manual_priority(
    db: Session,
    case: models.Case,
    level: str,
    *,
    actor_user_id: int,
    reason: str,
    audit_events: list[models.CasePriorityAudit] | None = None,
) -> None:
    previous_score = case.priority_score
    previous_level = case.priority_level
    override_state_before = (case.priority_override, case.manual_priority)
    was_overridden = case.priority_override
    case.priority_override = True
    case.manual_priority = level
    recalculate_case_priority(
        db,
        case,
        actor_user_id=actor_user_id,
        reason=reason,
        event_type="manual_override",
        override_state_before=override_state_before,
        audit_events=audit_events,
    )
    if was_overridden and previous_score == case.priority_score and previous_level == case.priority_level:
        case.priority_updated_at = datetime.now(timezone.utc)
        audit = _add_audit(
            db,
            case,
            event_type="manual_override",
            previous_score=previous_score,
            previous_level=previous_level,
            actor_user_id=actor_user_id,
            reason=reason,
            previous_override_state=override_state_before,
        )
        if audit_events is not None:
            audit_events.append(audit)
    elif not was_overridden and not (
        previous_score != case.priority_score
        or previous_level != case.priority_level
    ):
        case.priority_updated_at = datetime.now(timezone.utc)
        audit = _add_audit(
            db,
            case,
            event_type="manual_override",
            previous_score=previous_score,
            previous_level=previous_level,
            actor_user_id=actor_user_id,
            reason=reason,
            previous_override_state=override_state_before,
        )
        if audit_events is not None:
            audit_events.append(audit)


def remove_manual_priority(
    db: Session,
    case: models.Case,
    *,
    actor_user_id: int,
    reason: str,
    audit_events: list[models.CasePriorityAudit] | None = None,
) -> None:
    previous_score = case.priority_score
    previous_level = case.priority_level
    override_state_before = (case.priority_override, case.manual_priority)
    case.priority_override = False
    case.manual_priority = None
    changed = recalculate_case_priority(
        db,
        case,
        actor_user_id=actor_user_id,
        reason=reason,
        event_type="override_removed",
        override_state_before=override_state_before,
        audit_events=audit_events,
    )
    if not changed:
        case.priority_updated_at = datetime.now(timezone.utc)
        audit = _add_audit(
            db,
            case,
            event_type="override_removed",
            previous_score=previous_score,
            previous_level=previous_level,
            actor_user_id=actor_user_id,
            reason=reason,
            previous_override_state=override_state_before,
        )
        if audit_events is not None:
            audit_events.append(audit)


def trigger_safety_escalation(
    db: Session,
    case: models.Case,
    *,
    actor_user_id: int,
    reason: str,
    audit_events: list[models.CasePriorityAudit] | None = None,
) -> None:
    if case.status in RESOLVED_STATUSES:
        raise ValueError("Resolved or closed cases cannot be escalated.")
    if case.urgent_escalated_at is not None:
        raise ValueError("This case already has an active safety escalation.")
    previous_score = case.priority_score
    previous_level = case.priority_level
    now = datetime.now(timezone.utc)
    case.urgent_escalated_at = now
    case.urgent_escalated_by_user_id = actor_user_id
    case.urgent_acknowledged_at = None
    case.urgent_acknowledged_by_user_id = None
    recalculate_case_priority(
        db,
        case,
        actor_user_id=actor_user_id,
        reason=reason,
        now=now,
        event_type="urgent_escalation",
        audit_events=audit_events,
    )
    audit = _add_audit(
        db,
        case,
        event_type="urgent_escalation_triggered",
        previous_score=previous_score,
        previous_level=previous_level,
        actor_user_id=actor_user_id,
        reason=reason,
    )
    if audit_events is not None:
        audit_events.append(audit)


def acknowledge_safety_escalation(
    db: Session,
    case: models.Case,
    *,
    actor_user_id: int,
    reason: str,
) -> None:
    if not is_active_safety_escalation(case):
        raise ValueError("This case has no active safety escalation.")
    if case.urgent_acknowledged_at is not None:
        raise ValueError("This safety escalation has already been acknowledged.")
    case.urgent_acknowledged_at = datetime.now(timezone.utc)
    case.urgent_acknowledged_by_user_id = actor_user_id
    _add_audit(
        db,
        case,
        event_type="urgent_escalation_acknowledged",
        previous_score=case.priority_score,
        previous_level=case.priority_level,
        actor_user_id=actor_user_id,
        reason=reason,
    )


def recalculate_time_sensitive_priorities(
    db: Session,
    *,
    now: datetime | None = None,
    batch_size: int = 200,
    audit_events: list[models.CasePriorityAudit] | None = None,
) -> int:
    """Recalculate active cases in bounded batches using one repeat-count query."""
    repeated_counts = {
        (student_id, category.lower()): count
        for student_id, category, count in (
            db.query(
                models.Case.student_id,
                func.lower(models.Case.category),
                func.count(models.Case.id),
            )
            .filter(
                models.Case.student_id.is_not(None),
                models.Case.status.notin_(RESOLVED_STATUSES),
            )
            .group_by(
                models.Case.student_id,
                func.lower(models.Case.category),
            )
            .all()
        )
    }
    last_id = 0
    updated = 0
    while True:
        cases = (
            db.query(models.Case)
            .filter(
                models.Case.id > last_id,
                models.Case.status.notin_(RESOLVED_STATUSES),
            )
            .order_by(models.Case.id.asc())
            .with_for_update()
            .limit(batch_size)
            .all()
        )
        if not cases:
            break
        batch_audits: list[models.CasePriorityAudit] = []
        for case in cases:
            count = repeated_counts.get(
                (case.student_id, case.category.lower()),
                0,
            )
            case_audits: list[models.CasePriorityAudit] = []
            if recalculate_case_priority(
                db,
                case,
                reason="scheduled_recalculation",
                now=now,
                repeated_unresolved=count > 1,
                audit_events=case_audits,
            ):
                updated += 1
            batch_audits.extend(case_audits)
            last_id = case.id
        db.commit()
        if audit_events is not None:
            audit_events.extend(batch_audits)
    return updated


def reassess_changed_case_priorities(
    db: Session,
    *,
    batch_size: int = 100,
    audit_events: list[models.CasePriorityAudit] | None = None,
) -> int:
    """Reassess only cases with stored AI inputs or a pending first assessment."""
    updated = 0
    last_id = 0
    while True:
        cases = (
            db.query(models.Case)
            .filter(
                models.Case.id > last_id,
                models.Case.status.notin_(RESOLVED_STATUSES),
                or_(
                    models.Case.priority_assessment_status == "awaiting_ai",
                    models.Case.priority_input_hash.is_not(None),
                    and_(
                        models.Case.severity == "unassessed",
                        models.Case.priority_input_hash.is_(None),
                    ),
                ),
            )
            .order_by(models.Case.id.asc())
            .limit(batch_size)
            .all()
        )
        if not cases:
            break
        for case in cases:
            last_id = case.id
            if priority_input_fingerprint(case) == case.priority_input_hash and (
                case.priority_assessment_status != "awaiting_ai"
            ):
                continue
            case_audits: list[models.CasePriorityAudit] = []
            if assess_case_priority_with_ai(
                db,
                case,
                reason="case_content_changed",
                audit_events=case_audits,
            ):
                updated += 1
                recalculate_related_unresolved_cases(
                    db,
                    case,
                    reason="related_case_reassessed",
                    audit_events=case_audits,
                )
                db.commit()
                if audit_events is not None:
                    audit_events.extend(case_audits)
        db.commit()
    return updated


def run_priority_recalculation() -> int:
    db = SessionLocal()
    try:
        audit_events: list[models.CasePriorityAudit] = []
        updated = recalculate_time_sensitive_priorities(
            db,
            audit_events=audit_events,
        )
        reassessed = reassess_changed_case_priorities(
            db,
            audit_events=audit_events,
        )
        if audit_events:
            from notifications import notify_priority_audit_events

            notify_priority_audit_events(db, audit_events)
        return updated + reassessed
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def priority_recalculation_interval() -> int:
    raw_value = os.getenv("MINDBRIDGE_PRIORITY_RECALC_INTERVAL_SECONDS", "3600")
    try:
        value = int(raw_value)
    except ValueError as error:
        raise RuntimeError(
            "MINDBRIDGE_PRIORITY_RECALC_INTERVAL_SECONDS must be an integer."
        ) from error
    if value < 60:
        raise RuntimeError(
            "MINDBRIDGE_PRIORITY_RECALC_INTERVAL_SECONDS must be at least 60."
        )
    return value
