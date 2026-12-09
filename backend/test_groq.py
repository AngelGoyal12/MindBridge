
import os

import pytest


@pytest.mark.skipif(
    os.getenv("MINDBRIDGE_RUN_EXTERNAL_AI_TESTS") != "1"
    or not os.getenv("GROQ_API_KEY"),
    reason="External AI integration tests are opt-in.",
)
def test_groq_connection():
    from ai_service.groq_service import test_groq_connection as connect

    assert "connected" in connect().lower()
