
import os
import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import models
from auth.dependencies import get_db, require_roles, require_csrf_token
from auth.roles import Role
from notifications import (
    create_notification,
    commit_and_deliver_notifications,
)


router = APIRouter(prefix="/api/v1/video/meetings", tags=["Video Consultation"])

JITSI_DOMAIN = os.getenv("JITSI_DOMAIN", "meet.jit.si")

def _check_meeting_time(db: Session, meeting):
    scheduled_start = meeting.scheduled_at

    # MySQL may return a naive datetime.
    # Our frontend sends UTC through toISOString().
    if scheduled_start.tzinfo is None:
        scheduled_start = scheduled_start.replace(tzinfo=timezone.utc)
    else:
        scheduled_start = scheduled_start.astimezone(timezone.utc)

    scheduled_end = scheduled_start + timedelta(
        minutes=meeting.duration_minutes
    )

    now = datetime.now(timezone.utc)

    if now >= scheduled_end:
        if meeting.status == "scheduled":
            meeting.status = "completed"
            db.commit()
            db.refresh(meeting)

        raise HTTPException(
            status_code=409,
            detail="This meeting has expired. Its scheduled duration is over.",
        )

    if now < scheduled_start:
        raise HTTPException(
            status_code=409,
            detail="This meeting has not started yet. Please join at the scheduled time.",
        )

    return scheduled_end

class MeetingCreate(BaseModel):
    case_id: int
    scheduled_at: datetime
    duration_minutes: int = Field(default=30, ge=15, le=120)


def _get_meeting_or_404(db: Session, meeting_id: int):
    meeting = (
        db.query(models.VideoMeeting)
        .filter(models.VideoMeeting.id == meeting_id)
        .first()
    )
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    return meeting


def _staff_can_access_case(db: Session, staff, case) -> bool:
    department = (staff.department or "").strip()

    if not department:
        return False

    if case.department == department:
        return True

    assigned_task = (
        db.query(models.DepartmentTask.id)
        .filter(
            models.DepartmentTask.case_id == case.id,
            models.DepartmentTask.department == department,
            models.DepartmentTask.assigned_staff_id == staff.id,
        )
        .first()
    )

    return assigned_task is not None


def _can_access_meeting(db: Session, user, meeting) -> bool:
    if user.role == Role.STUDENT.value:
        return meeting.student_id == user.id

    if user.role == Role.DEPARTMENT_STAFF.value:
        if meeting.created_by_user_id == user.id:
            return True

        case = db.query(models.Case).filter(
            models.Case.id == meeting.case_id
        ).first()

        return case is not None and _staff_can_access_case(db, user, case)

    return False

def _utc_isoformat(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)

    return value.isoformat()

def _meeting_response(meeting, include_room=False):
    return {
        "id": meeting.id,
        "case_id": meeting.case_id,
        "student_id": meeting.student_id,
        "scheduled_at": _utc_isoformat(meeting.scheduled_at),
        "duration_minutes": meeting.duration_minutes,
        "status": meeting.status,
        "student_consented": meeting.student_consented_at is not None,
        "room_name": meeting.room_name if include_room else None,
        "created_at": _utc_isoformat(meeting.created_at),
    }


@router.post("", status_code=201)
def create_video_meeting(
    payload: MeetingCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles(Role.DEPARTMENT_STAFF.value)
    ),
    _: None = Depends(require_csrf_token),
):
    case = (
        db.query(models.Case)
        .filter(models.Case.id == payload.case_id)
        .first()
    )

    if case is None or not _staff_can_access_case(db, current_user, case):
        raise HTTPException(status_code=404, detail="Case not found.")

    if case.student_id is None:
        raise HTTPException(
            status_code=409,
            detail="This case has no linked student account.",
        )

    if payload.scheduled_at.tzinfo is None:
        raise HTTPException(
            status_code=422,
            detail="Please provide scheduled_at with a timezone.",
        )

    if payload.scheduled_at <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=422,
            detail="Meeting must be scheduled for a future time.",
        )

    meeting = models.VideoMeeting(
        case_id=case.id,
        student_id=case.student_id,
        created_by_user_id=current_user.id,
        room_name=f"mindbridge-{uuid.uuid4().hex}",
        scheduled_at=payload.scheduled_at,
        duration_minutes=payload.duration_minutes,
        status="scheduled",
    )

    db.add(meeting)
    db.flush()

    notification = create_notification(
        db,
        case.student_id,
        "Video consultation invitation",
        "Your counsellor has scheduled a video consultation. Open MindBridge to review and accept the invitation.",
        "video_consultation",
        case.id,
        commit=False,
    )

    commit_and_deliver_notifications(db, [notification])
    db.refresh(meeting)

    return _meeting_response(meeting)


@router.get("")
def get_video_meetings(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles(
            Role.STUDENT.value,
            Role.DEPARTMENT_STAFF.value,
        )
    ),
):
    query = db.query(models.VideoMeeting)

    if current_user.role == Role.STUDENT.value:
        query = query.filter(
            models.VideoMeeting.student_id == current_user.id
        )
    else:
        query = query.filter(
            models.VideoMeeting.created_by_user_id == current_user.id
        )

    meetings = query.order_by(
        models.VideoMeeting.scheduled_at.desc()
    ).all()

    return [
        _meeting_response(
            meeting,
            include_room=(
                current_user.role == Role.DEPARTMENT_STAFF.value
                or meeting.student_consented_at is not None
            ),
        )
        for meeting in meetings
    ]


@router.post("/{meeting_id}/consent")
def consent_to_video_meeting(
    meeting_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles(Role.STUDENT.value)
    ),
    _: None = Depends(require_csrf_token),
):
    meeting = _get_meeting_or_404(db, meeting_id)

    if meeting.student_id != current_user.id:
        raise HTTPException(status_code=404, detail="Meeting not found.")

    if meeting.status != "scheduled":
        raise HTTPException(
            status_code=409,
            detail="This meeting is no longer scheduled.",
        )

    meeting.student_consented_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(meeting)

    return {
        "message": "Consent recorded.",
        **_meeting_response(meeting, include_room=True),
    }


@router.get("/{meeting_id}/join")
def get_meeting_join_details(
    meeting_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles(
            Role.STUDENT.value,
            Role.DEPARTMENT_STAFF.value,
        )
    ),
):
    meeting = _get_meeting_or_404(db, meeting_id)

    if not _can_access_meeting(db, current_user, meeting):
        raise HTTPException(status_code=404, detail="Meeting not found.")

    if meeting.status != "scheduled":
        raise HTTPException(
            status_code=409,
            detail="This meeting is not available to join.",
        )

    _check_meeting_time(db, meeting)

    if meeting.student_consented_at is None:
        raise HTTPException(
            status_code=403,
            detail="Please provide consent before joining.",
        )

    return {
        "meeting_id": meeting.id,
        "room_name": meeting.room_name,
        "domain": JITSI_DOMAIN,
        "display_name": current_user.name,
        "scheduled_at": _utc_isoformat(meeting.scheduled_at),
        "duration_minutes": meeting.duration_minutes,
    }
