
from .embedding_service import generate_embeddings


def identify_document_category(question: str):
    question = question.lower()

    category_keywords = {
        "Library-Rules.pdf": [
            "library", "book", "books", "issue", "return",
            "reading room", "fine", "librarian"
        ],
        "Hostel-Rules.pdf": [
            "hostel", "warden", "room", "mess",
            "宿", "宿房", "hostel fee", "hostel rules"
        ],
        "Transport-Policy.pdf": [
            "transport", "bus", "route", "bus fee",
            "pickup", "drop", "vehicle"
        ],
        "Student-Discipline-Policy.pdf": [
            "discipline", "misconduct", "punishment",
            "ragging", "suspension", "attendance",
            "behavior", "behaviour"
        ]
    }

    matched_categories = []

    for document, keywords in category_keywords.items():
        if any(keyword in question for keyword in keywords):
            matched_categories.append(document)

    return matched_categories


def retrieve_relevant_documents(
    question: str,
    vector_store,
    top_k: int = 5,
    min_score: float = 0.40,
):
    query_embedding = generate_embeddings([question])[0]
    
    preferred_documents = identify_document_category(question)

    # Retrieve a wider set of candidates first
    results = vector_store.search(
        query_embedding,
        top_k=10
    )

    print("\n--- RAG SIMILARITY SCORES ---")

    for result in results:
        print(
            result.get("source"),
            "Page:", result.get("page"),
            "Score:", round(result.get("score", 0), 4)
        )

    relevant_results = [
        result
        for result in results
        if result.get("score", 0) >= min_score
    ]
    
    # Prioritize chunks from the identified document category
    if preferred_documents:
        category_results = [
            result
            for result in relevant_results
            if result.get("source") in preferred_documents
        ]

        # Use category filtering only when matching chunks exist
        if category_results:
            relevant_results = category_results

    # Keep only the highest-scoring chunks
    relevant_results.sort(
        key=lambda result: result.get("score", 0),
        reverse=True
    )

    return relevant_results[:top_k]
