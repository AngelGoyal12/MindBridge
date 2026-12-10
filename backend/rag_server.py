import os
import hmac
import logging

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

load_dotenv()

from ai_service.rag.rag_chat_service import (
    initialize_rag,
    ask_university_chatbot,
)

logging.basicConfig(level=logging.INFO)

SECRET = os.getenv("RAG_SHARED_SECRET", "").strip()

if not SECRET:
    raise RuntimeError("RAG_SHARED_SECRET missing in .env")

app = FastAPI(docs_url=None, redoc_url=None)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    chat_history: list[dict] = Field(default_factory=list)


@app.on_event("startup")
def startup():
    initialize_rag()
    print("MindBridge Local RAG Ready!")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask")
def ask(
    data: ChatRequest,
    token: str = Header(default="", alias="X-RAG-Bridge-Token")
):
    if not hmac.compare_digest(token, SECRET):
        raise HTTPException(status_code=401, detail="Unauthorized")

    result = ask_university_chatbot(
        data.question,
        chat_history=data.chat_history
    )

    return {
        "answer": result["answer"],
        "sources": result.get("sources", [])
    }