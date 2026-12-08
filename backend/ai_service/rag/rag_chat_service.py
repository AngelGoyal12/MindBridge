
import os
from groq import Groq

from .document_loader import build_knowledge_base
from .retrieval_service import (
    retrieve_relevant_documents,
    identify_document_category
)

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

MODEL_NAME = "openai/gpt-oss-120b"

vector_store = None


def initialize_rag():
    global vector_store

    vector_store = build_knowledge_base()
    print("RAG knowledge base initialized successfully!")


def is_ambiguous_question(question: str):
    question = question.lower().strip().rstrip("?.! ")

    ambiguous_questions = [
        "what are the rules",
        "what are rules",
        "tell me the rules",
        "tell me rules",
        "explain the rules",
        "explain rules",
        "what are the policies",
        "what are policies",
        "tell me about the rules",
        "explain the policies",
        "what rules",
        "rules"
    ]

    return question in ambiguous_questions


def get_selected_category(question: str):
    categories = {
        "1": "Hostel Rules",
        "2": "Library Rules",
        "3": "Transport Policy",
        "4": "Student Discipline Policy"
    }

    return categories.get(question.strip())


def ask_university_chatbot(
    question: str,
    chat_history: list = None
):
    if vector_store is None:
        raise RuntimeError("RAG knowledge base is not initialized")

    chat_history = chat_history or []
    chat_history = chat_history[-6:]

    # Ask for clarification when the question is ambiguous
    if is_ambiguous_question(question):
        return {
            "answer": (
                "Which university rules would you like to know about?\n\n"
                "1. Hostel Rules\n"
                "2. Library Rules\n"
                "3. Transport Policy\n"
                "4. Student Discipline Policy\n\n"
                "Please specify a category so I can help you."
            ),
            "sources": []
        }

    # Check whether the student is selecting a category
    clarification_was_shown = any(
        message.get("role") == "assistant"
        and isinstance(message.get("content"), str)
        and "Which university rules would you like to know about?"
        in message.get("content", "")
        for message in chat_history
    )

    selected_category = get_selected_category(question)

    category_questions = {
        "Hostel Rules": "What are the hostel rules?",
        "Library Rules": "What are the library rules?",
        "Transport Policy": "What is the university transport policy?",
        "Student Discipline Policy": (
            "What is the student discipline policy?"
        )
    }

    if selected_category and clarification_was_shown:
        question = category_questions[selected_category]

    # Identify the topic
    current_categories = identify_document_category(question)

    if current_categories:
        retrieval_question = question
    else:
        previous_user_questions = [
            message["content"]
            for message in chat_history
            if message.get("role") == "user"
            and isinstance(message.get("content"), str)
        ]

        if previous_user_questions:
            retrieval_question = (
                f"{previous_user_questions[-1]} {question}"
            )
        else:
            retrieval_question = question

    # Retrieve relevant university documents
    documents = retrieve_relevant_documents(
        retrieval_question,
        vector_store,
        top_k=5,
        min_score=0.55
    )

    if not documents:
        return {
            "answer": 
                "I could not find relevant information in the available university documents.",
                "sources": []
        }

    # Prepare document context
    context = "\n\n".join(
        f"Source: {doc['source']}, Page: {doc['page']}\n{doc['text']}"
        for doc in documents
    )

    messages = [
        {
            "role": "system",
            "content": (
                "You are MindBridge's Chitkara University support assistant. "
                "Answer using ONLY the provided university document context.\n\n"
                "Rules:\n"
                "1. Answer the exact question asked.\n"
                "2. Never invent fees, dates, rules, penalties or procedures.\n"
                "3. If information is missing, clearly say the documents "
                "do not specify it.\n"
                "4. Use simple and clear language.\n"
                "5. Do not use outside knowledge.\n"
                "6. Never use tables. Use numbered headings and bullet points.\n"
                "7. Keep answers concise but complete.\n"
                "8. Use conversation history only to understand follow-up "
                "questions. The document context is the only factual source."
            )
        }
    ]

    # Add recent conversation history
    for message in chat_history:
        role = message.get("role")
        content = message.get("content")

        if (
            role in ["user", "assistant"]
            and isinstance(content, str)
            and content.strip()
        ):
            messages.append({
                "role": role,
                "content": content
            })

    # Add current question and document context
    messages.append({
        "role": "user",
        "content": (
            f"University document context:\n{context}\n\n"
            f"Student question: {question}"
        )
    })

    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=messages,
        temperature=0.2,
        max_completion_tokens=800
    )

    answer = response.choices[0].message.content

    unique_sources = {
        (doc["source"], doc["page"]): {
            "document": doc["source"],
            "page": doc["page"]
        }
        for doc in documents
    }

    return {
        "answer": answer,
        "sources": list(unique_sources.values())
    }
