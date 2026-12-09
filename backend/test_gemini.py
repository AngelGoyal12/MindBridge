
import os

import pytest


@pytest.mark.skipif(
    os.getenv("MINDBRIDGE_RUN_EXTERNAL_AI_TESTS") != "1"
    or not os.getenv("GEMINI_API_KEY"),
    reason="External AI integration tests are opt-in.",
)
def test_gemini_connection():
    from ai_service.gemini_service import test_gemini_connection as connect

    assert "connected" in connect().lower()
