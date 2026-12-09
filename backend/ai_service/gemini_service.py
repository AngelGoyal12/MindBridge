
import os
from google import genai
from dotenv import load_dotenv

load_dotenv()

def get_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    return genai.Client(api_key=api_key)


def test_gemini_connection():
    response = get_gemini_client().interactions.create(
        model="gemini-3.8-flash",
        input="Reply with exactly: Gemini connected successfully"
    )

    return response.output_text
