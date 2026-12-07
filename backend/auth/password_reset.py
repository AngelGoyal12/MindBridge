import hashlib
import logging
import secrets
import smtplib
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

import models
from auth.dependencies import get_db
from auth.email_verification import send_password_reset_email
from auth.schemas import validate_strong_password
from auth.security import hash_password


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])

RESET_TOKEN_EXPIRATION_MINUTES = 30
RATE_LIMIT_WINDOW_SECONDS = 15 * 60
RESET_REQUEST_LIMIT = 5
RESET_VALIDATION_LIMIT = 20
RESET_CONFIRM_LIMIT = 10

_rate_limit_attempts: dict[str, list[float]] = {}
_rate_limit_lock = threading.Lock()


class PasswordResetRequest(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, email: object) -> object:
        return email.strip().lower() if isinstance(email, str) else email


class PasswordResetTokenRequest(BaseModel):
    token: str = Field(min_length=32, max_length=128)


class PasswordResetConfirmRequest(PasswordResetTokenRequest):
    password: str = Field(min_length=12, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)

    @field_validator("password")
    @classmethod
    def enforce_password_policy(cls, password: str) -> str:
        return validate_strong_password(password)

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm password must match.")
        return self


def _client_key(request: Request, action: str) -> str:
    remote_host = request.client.host if request.client else "unknown"
    hashed_host = hashlib.sha256(remote_host.encode("utf-8")).hexdigest()
    return f"{action}:{hashed_host}"


def _rate_limit_retry_after(key: str, limit: int) -> int | None:
    now = time.monotonic()
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS
    with _rate_limit_lock:
        for existing_key in list(_rate_limit_attempts):
            recent = [
                attempt
                for attempt in _rate_limit_attempts[existing_key]
                if attempt > cutoff
            ]
            if recent:
                _rate_limit_attempts[existing_key] = recent
            else:
                del _rate_limit_attempts[existing_key]

        recent = _rate_limit_attempts.get(key, [])
        if len(recent) >= limit:
            return max(
                1,
                int(recent[0] + RATE_LIMIT_WINDOW_SECONDS - now) + 1,
            )
        recent.append(now)
        _rate_limit_attempts[key] = recent
    return None


def reset_rate_limits() -> None:
    with _rate_limit_lock:
        _rate_limit_attempts.clear()


def _enforce_rate_limit(request: Request, action: str, limit: int) -> None:
    retry_after = _rate_limit_retry_after(_client_key(request, action), limit)
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many password reset attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _find_valid_token(db: Session, token: str) -> models.PasswordResetToken:
    reset_record = (
        db.query(models.PasswordResetToken)
        .filter(models.PasswordResetToken.token_hash == _hash_token(token))
        .with_for_update()
        .first()
    )
    now = datetime.now(timezone.utc)
    if (
        reset_record is None
        or reset_record.used_at is not None
        or _as_utc(reset_record.expires_at) <= now
    ):
        raise HTTPException(
            status_code=400,
            detail="This password reset link is invalid or expired.",
        )
    return reset_record


@router.post("/password-reset/request", status_code=202)
def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    _enforce_rate_limit(request, "request", RESET_REQUEST_LIMIT)
    user = (
        db.query(models.User)
        .filter(models.User.email == str(payload.email).lower())
        .first()
    )
    if user is not None:
        now = datetime.now(timezone.utc)
        raw_token = secrets.token_urlsafe(32)
        reset_record = models.PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_token(raw_token),
            expires_at=now
            + timedelta(minutes=RESET_TOKEN_EXPIRATION_MINUTES),
        )
        try:
            (
                db.query(models.PasswordResetToken)
                .filter(
                    models.PasswordResetToken.user_id == user.id,
                    models.PasswordResetToken.used_at.is_(None),
                )
                .update(
                    {models.PasswordResetToken.used_at: now},
                    synchronize_session=False,
                )
            )
            db.add(reset_record)
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            logger.exception("Could not save a password reset request.")
            raise HTTPException(
                status_code=503,
                detail="Password reset is temporarily unavailable.",
            ) from None

        try:
            send_password_reset_email(
                user.email,
                raw_token,
                RESET_TOKEN_EXPIRATION_MINUTES,
            )
        except (OSError, RuntimeError, smtplib.SMTPException) as error:
            reset_record.used_at = datetime.now(timezone.utc)
            try:
                db.commit()
            except SQLAlchemyError:
                db.rollback()
                logger.exception(
                    "Could not invalidate an undelivered password reset token."
                )
            logger.error(
                "Password reset email delivery failed (%s).",
                type(error).__name__,
            )

    return {
        "message": (
            "If an account exists for that email, a password reset link "
            "will be sent shortly."
        )
    }


@router.post("/password-reset/validate")
def validate_password_reset_token(
    payload: PasswordResetTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    _enforce_rate_limit(request, "validate", RESET_VALIDATION_LIMIT)
    _find_valid_token(db, payload.token)
    return {"valid": True}


@router.post("/password-reset/confirm")
def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    _enforce_rate_limit(request, "confirm", RESET_CONFIRM_LIMIT)
    reset_record = _find_valid_token(db, payload.token)
    now = datetime.now(timezone.utc)
    try:
        user = (
            db.query(models.User)
            .filter(models.User.id == reset_record.user_id)
            .with_for_update()
            .first()
        )
        if user is None:
            raise HTTPException(
                status_code=400,
                detail="This password reset link is invalid or expired.",
            )
        user.password_hash = hash_password(payload.password)
        reset_record.used_at = now
        (
            db.query(models.UserSession)
            .filter(
                models.UserSession.user_id == user.id,
                models.UserSession.revoked_at.is_(None),
            )
            .update(
                {models.UserSession.revoked_at: now},
                synchronize_session=False,
            )
        )
        (
            db.query(models.PasswordResetToken)
            .filter(
                models.PasswordResetToken.user_id == user.id,
                models.PasswordResetToken.id != reset_record.id,
                models.PasswordResetToken.used_at.is_(None),
            )
            .update(
                {models.PasswordResetToken.used_at: now},
                synchronize_session=False,
            )
        )
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Could not complete a password reset.")
        raise HTTPException(
            status_code=503,
            detail="Password reset is temporarily unavailable.",
        ) from None

    return {"message": "Your password has been reset. Please sign in."}
