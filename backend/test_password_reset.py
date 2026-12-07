from datetime import datetime, timedelta, timezone

import models
from auth.dependencies import get_db


def _request_reset(test_client, email):
    return test_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": email},
    )


def _token_from_link(sent_tokens):
    assert len(sent_tokens) == 1
    return sent_tokens[0]


def test_reset_request_is_generic_and_only_persists_token_hash(
    test_client,
    test_student,
    monkeypatch,
):
    import auth.password_reset as password_reset

    sent_tokens = []
    monkeypatch.setattr(
        password_reset,
        "send_password_reset_email",
        lambda _email, token, _expiration: sent_tokens.append(token),
    )

    registered = _request_reset(test_client, test_student["email"])
    unknown = _request_reset(test_client, "unknown@college.example.edu.in")

    assert registered.status_code == unknown.status_code == 202
    assert registered.json() == unknown.json()
    token = _token_from_link(sent_tokens)

    db = next(test_client.app.dependency_overrides[get_db]())
    try:
        record = db.query(models.PasswordResetToken).one()
        assert record.token_hash != token
        assert record.token_hash == password_reset._hash_token(token)
        assert record.expires_at > datetime.now(timezone.utc).replace(tzinfo=None)
    finally:
        db.close()


def test_reset_email_uses_frontend_reset_route(monkeypatch):
    import auth.email_verification as email_verification

    sent_messages = []
    monkeypatch.setattr(email_verification, "send_email", sent_messages.append)

    email_verification.send_password_reset_email(
        "student@college.example.edu.in",
        "opaque-reset-token",
        30,
    )

    assert len(sent_messages) == 1
    message = sent_messages[0]
    assert message["To"] == "student@college.example.edu.in"
    assert message["Subject"] == "Reset your MindBridge password"
    assert (
        "http://localhost:5173/reset-password#token=opaque-reset-token"
        in message.get_content()
    )
    assert "30 minutes" in message.get_content()


def test_reset_rejects_invalid_expired_and_reused_tokens(
    test_client,
    test_student,
    monkeypatch,
):
    import auth.password_reset as password_reset

    sent_tokens = []
    monkeypatch.setattr(
        password_reset,
        "send_password_reset_email",
        lambda _email, token, _expiration: sent_tokens.append(token),
    )
    assert _request_reset(test_client, test_student["email"]).status_code == 202
    token = _token_from_link(sent_tokens)

    invalid = test_client.post(
        "/api/v1/auth/password-reset/validate",
        json={"token": "x" * 43},
    )
    assert invalid.status_code == 400

    db = next(test_client.app.dependency_overrides[get_db]())
    try:
        record = db.query(models.PasswordResetToken).one()
        record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()

    expired = test_client.post(
        "/api/v1/auth/password-reset/validate",
        json={"token": token},
    )
    assert expired.status_code == 400


def test_reset_changes_password_and_revokes_sessions(
    test_client,
    test_student,
    monkeypatch,
):
    import auth.password_reset as password_reset
    sent_tokens = []
    monkeypatch.setattr(
        password_reset,
        "send_password_reset_email",
        lambda _email, token, _expiration: sent_tokens.append(token),
    )
    login = test_client.post(
        "/api/v1/auth/login",
        json={
            "email": test_student["email"],
            "password": test_student["password"],
        },
    )
    assert login.status_code == 200
    assert _request_reset(test_client, test_student["email"]).status_code == 202
    token = _token_from_link(sent_tokens)

    validated = test_client.post(
        "/api/v1/auth/password-reset/validate",
        json={"token": token},
    )
    assert validated.status_code == 200

    mismatch = test_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "token": token,
            "password": "ReplacementPassword123!",
            "confirm_password": "DifferentPassword123!",
        },
    )
    assert mismatch.status_code == 422

    completed = test_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "token": token,
            "password": "ReplacementPassword123!",
            "confirm_password": "ReplacementPassword123!",
        },
    )
    assert completed.status_code == 200
    assert test_client.get("/api/v1/auth/me").status_code == 401

    assert test_client.post(
        "/api/v1/auth/login",
        json={
            "email": test_student["email"],
            "password": test_student["password"],
        },
    ).status_code == 401
    assert test_client.post(
        "/api/v1/auth/login",
        json={
            "email": test_student["email"],
            "password": "ReplacementPassword123!",
        },
    ).status_code == 200

    replay = test_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "token": token,
            "password": "AnotherReplacement123!",
            "confirm_password": "AnotherReplacement123!",
        },
    )
    assert replay.status_code == 400

    db = next(test_client.app.dependency_overrides[get_db]())
    try:
        sessions = db.query(models.UserSession).all()
        assert len(sessions) == 2
        assert sum(session.revoked_at is not None for session in sessions) == 1
        record = db.query(models.PasswordResetToken).one()
        assert record.used_at is not None
    finally:
        db.close()


def test_reset_request_email_failure_keeps_generic_response_and_invalidates_token(
    test_client,
    test_student,
    monkeypatch,
):
    import smtplib

    import auth.password_reset as password_reset

    sent_tokens = []

    def fail_delivery(_email, token, _expiration):
        sent_tokens.append(token)
        raise smtplib.SMTPException("delivery failed")

    monkeypatch.setattr(
        password_reset,
        "send_password_reset_email",
        fail_delivery,
    )
    response = _request_reset(test_client, test_student["email"])
    assert response.status_code == 202
    assert "If an account exists" in response.json()["message"]

    db = next(test_client.app.dependency_overrides[get_db]())
    try:
        record = db.query(models.PasswordResetToken).one()
        assert record.used_at is not None
    finally:
        db.close()


def test_reset_requests_are_rate_limited_by_client(
    test_client,
    monkeypatch,
):
    import auth.password_reset as password_reset

    monkeypatch.setattr(
        password_reset,
        "send_password_reset_email",
        lambda *_args: None,
    )
    responses = [
        _request_reset(test_client, f"unknown-{index}@college.example.edu.in")
        for index in range(password_reset.RESET_REQUEST_LIMIT)
    ]
    assert all(response.status_code == 202 for response in responses)

    limited = _request_reset(test_client, "another@college.example.edu.in")
    assert limited.status_code == 429
    assert limited.headers["Retry-After"]
