import json
from types import SimpleNamespace

import httpx
import pytest
from groq import APITimeoutError, RateLimitError

from ai_service import priority_assessment
from ai_service.groq_service import MODEL_NAME
from ai_service.priority_assessment import (
    CasePriorityPrediction,
    PriorityAssessmentUnavailable,
    predict_case_priority,
)
import priority_service
from test_auth import _create_test_user
from test_tasks import _submit_case


def _groq_result(payload):
    content = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=content),
            )
        ]
    )


class _FakeCompletions:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error
        return self.result


class _FakeGroqClient:
    def __init__(self, completions):
        self.chat = SimpleNamespace(completions=completions)
        self.options = None

    def with_options(self, **kwargs):
        self.options = kwargs
        return self


def _fake_groq_client(completions):
    return _FakeGroqClient(completions)


def _assessed_payload(priority, severity, urgency):
    return {
        "recommended_priority": priority,
        "severity": severity,
        "urgency": urgency,
        "confidence": 0.91,
        "explanation": "Reported details support this advisory assessment.",
        "assessment_status": "assessed",
        "severity_indicators": ["A specific concern was reported."],
        "urgency_indicators": ["Support was requested soon."],
    }


@pytest.mark.parametrize(
    ("priority", "severity", "urgency"),
    [
        ("low", "low", "routine"),
        ("medium", "medium", "soon"),
        ("high", "high", "urgent"),
        ("critical", "critical", "immediate"),
    ],
)
def test_groq_priority_assessment_validates_all_recommendation_levels(
    monkeypatch,
    priority,
    severity,
    urgency,
):
    completions = _FakeCompletions(
        result=_groq_result(
            _assessed_payload(priority, severity, urgency)
        )
    )
    client = _fake_groq_client(completions)
    monkeypatch.setattr(
        priority_assessment,
        "get_groq_client",
        lambda: client,
    )

    prediction = predict_case_priority(
        title="Academic concern",
        description="A student needs help understanding coursework.",
        category="academic",
        ai_category="academic_support",
    )

    assert prediction.recommended_priority == priority
    assert prediction.severity == severity
    assert prediction.urgency == urgency
    assert prediction.assessment_status == "assessed"
    assert prediction.assessment_source == "groq"
    assert prediction.severity_indicators
    assert prediction.urgency_indicators
    assert completions.kwargs["model"] == MODEL_NAME
    assert completions.kwargs["response_format"] == {"type": "json_object"}
    assert client.options == {"max_retries": 1}
    assert completions.kwargs["timeout"] == (
        priority_assessment.PRIORITY_ASSESSMENT_TIMEOUT_SECONDS
    )


def test_groq_request_redacts_identifiers_and_requests_review_for_ambiguity(
    monkeypatch,
):
    payload = {
        "recommended_priority": None,
        "severity": None,
        "urgency": None,
        "confidence": 0.31,
        "explanation": "The report lacks enough detail for a reliable assessment.",
        "assessment_status": "awaiting_review",
        "severity_indicators": [],
        "urgency_indicators": [],
    }
    completions = _FakeCompletions(result=_groq_result(payload))
    client = _fake_groq_client(completions)
    monkeypatch.setattr(
        priority_assessment,
        "get_groq_client",
        lambda: client,
    )

    prediction = predict_case_priority(
        title="My name is Jane Doe",
        description=(
            "Contact me at jane.doe@example.edu or +91 98765 43210. "
            "My roll no: CSE2026-99."
        ),
        category="emotional_support",
        ai_category=None,
    )

    request_text = completions.kwargs["messages"][1]["content"]
    assert "jane.doe@example.edu" not in request_text
    assert "98765 43210" not in request_text
    assert "Jane Doe" not in request_text
    assert "CSE2026-99" not in request_text
    assert prediction.assessment_status == "awaiting_review"
    assert prediction.recommended_priority is None


@pytest.mark.parametrize(
    "content",
    [
        "not-json",
        json.dumps({"recommended_priority": "urgent"}),
        json.dumps(
            {
                **_assessed_payload("high", "high", "urgent"),
                "unexpected": True,
            }
        ),
        json.dumps(
            {
                **_assessed_payload("low", "low", "routine"),
                "recommended_priority": None,
            }
        ),
    ],
)
def test_invalid_groq_responses_fail_closed(monkeypatch, content):
    completions = _FakeCompletions(result=_groq_result(content))
    client = _fake_groq_client(completions)
    monkeypatch.setattr(
        priority_assessment,
        "get_groq_client",
        lambda: client,
    )

    with pytest.raises(PriorityAssessmentUnavailable):
        predict_case_priority(
            title="Case",
            description="Reported concern.",
            category="other",
            ai_category=None,
        )


@pytest.mark.parametrize("provider_error", ["timeout", "rate_limit"])
def test_groq_timeout_and_rate_limits_fail_closed(monkeypatch, provider_error):
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    if provider_error == "timeout":
        error = APITimeoutError(request=request)
    else:
        response = httpx.Response(429, request=request)
        error = RateLimitError(
            "Rate limited.",
            response=response,
            body=None,
        )
    completions = _FakeCompletions(error=error)
    client = _fake_groq_client(completions)
    monkeypatch.setattr(
        priority_assessment,
        "get_groq_client",
        lambda: client,
    )

    with pytest.raises(PriorityAssessmentUnavailable):
        predict_case_priority(
            title="Case",
            description="Reported concern.",
            category="other",
            ai_category=None,
        )


def test_missing_groq_api_key_fails_closed(monkeypatch):
    monkeypatch.setattr(
        priority_assessment,
        "get_groq_client",
        lambda: (_ for _ in ()).throw(
            RuntimeError("GROQ_API_KEY is not configured.")
        ),
    )

    with pytest.raises(PriorityAssessmentUnavailable):
        predict_case_priority(
            title="Case",
            description="Reported concern.",
            category="other",
            ai_category=None,
        )


def test_provider_failure_leaves_submitted_case_awaiting_review(
    test_client,
    test_student,
    monkeypatch,
):
    monkeypatch.setattr(
        priority_assessment,
        "get_groq_client",
        lambda: (_ for _ in ()).throw(
            RuntimeError("GROQ_API_KEY is not configured.")
        ),
    )
    monkeypatch.setattr(
        priority_service,
        "predict_case_priority",
        priority_assessment.predict_case_priority,
    )

    case = _submit_case(
        test_client,
        test_student,
        title="Academic support",
        description="I need help understanding an assignment.",
        category="academic",
    )

    assert case["priority_level"] == "awaiting_review"
    assert case["priority_score"] is None
    assert case["priority_assessment_status"] == "awaiting_review"
    assert case["priority_source"] == "awaiting_review"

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
        assert history.assessment_status == "unavailable"
        assert history.confidence is None
    finally:
        generator.close()


def test_ai_assessment_preserves_staff_priority_override(
    test_client,
    test_student,
    monkeypatch,
):
    from auth.dependencies import get_db
    from main import app
    from priority_service import assess_case_priority_with_ai, set_manual_priority
    import models

    case = _submit_case(test_client, test_student)
    admin_id = _create_test_user(
        "admin",
        "groq-priority-override-admin@example.com",
    )
    monkeypatch.setattr(
        priority_service,
        "predict_case_priority",
        lambda **_kwargs: CasePriorityPrediction(
            recommended_priority="critical",
            severity="critical",
            urgency="immediate",
            confidence=0.98,
            explanation="The report describes an immediate concern.",
            assessment_status="assessed",
            severity_indicators=["A serious concern was reported."],
            urgency_indicators=["Immediate support was requested."],
        ),
    )

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        stored_case = db.query(models.Case).filter_by(id=case["id"]).one()
        set_manual_priority(
            db,
            stored_case,
            "high",
            actor_user_id=admin_id,
            reason="Staff review",
        )
        db.commit()
        assert assess_case_priority_with_ai(
            db,
            stored_case,
            reason="case_content_changed",
            force=True,
        )
        db.commit()
        db.refresh(stored_case)

        assert stored_case.priority_override is True
        assert stored_case.manual_priority == "high"
        assert stored_case.priority_level == "high"
        assert stored_case.priority_source == "manual_override"
    finally:
        generator.close()


def test_ai_assessment_cannot_downgrade_verified_escalation(
    test_client,
    test_student,
    monkeypatch,
):
    from auth.dependencies import get_db
    from main import app
    from priority_service import (
        assess_case_priority_with_ai,
        trigger_safety_escalation,
    )
    import models

    case = _submit_case(test_client, test_student)
    admin_id = _create_test_user(
        "admin",
        "groq-priority-escalation-admin@example.com",
    )
    monkeypatch.setattr(
        priority_service,
        "predict_case_priority",
        lambda **_kwargs: CasePriorityPrediction(
            recommended_priority="low",
            severity="low",
            urgency="routine",
            confidence=0.99,
            explanation="The model found no urgent indicators.",
            assessment_status="assessed",
            severity_indicators=[],
            urgency_indicators=[],
        ),
    )

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        stored_case = db.query(models.Case).filter_by(id=case["id"]).one()
        trigger_safety_escalation(
            db,
            stored_case,
            actor_user_id=admin_id,
            reason="Verified immediate safety concern",
        )
        db.commit()
        assert assess_case_priority_with_ai(
            db,
            stored_case,
            reason="case_content_changed",
            force=True,
        )
        db.commit()
        db.refresh(stored_case)

        assert stored_case.urgent_escalated_at is not None
        assert stored_case.priority_level == "critical"
        assert stored_case.priority_score == 100
        assert stored_case.priority_source == "verified_safety"
    finally:
        generator.close()
