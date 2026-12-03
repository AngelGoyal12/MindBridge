from functools import lru_cache

from sentence_transformers import SentenceTransformer


@lru_cache(maxsize=1)
def get_embedding_model():
    return SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")


def find_similar_cases(
    current_case,
    candidate_cases,
    vectorizer=None,
    top_n=3,
    threshold=0.45
):
    if not candidate_cases:
        return []

    model = get_embedding_model()

    current_text = (
        f"{current_case.title}. {current_case.description}"
    )

    candidate_texts = [
        f"{case.title}. {case.description}"
        for case in candidate_cases
    ]

    all_texts = [current_text] + candidate_texts

    embeddings = model.encode(
        all_texts,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    scores = embeddings[1:] @ embeddings[0]

    current_category = str(
        getattr(current_case.category, "value", current_case.category)
    ).lower()

    results = []

    for case, score in zip(candidate_cases, scores):
        similarity = float(score)

        # Reject weak semantic matches.
        if similarity < threshold:
            continue

        candidate_category = str(
            getattr(case.category, "value", case.category)
        ).lower()

        # Same category provides a small ranking boost.
        category_boost = (
            0.03 if current_category == candidate_category else 0
        )

        results.append({
            "case_id": case.id,
            "title": case.title,
            "category": case.category,
            "status": case.status,
            "similarity": round(max(0, similarity) * 100, 2),
            "_ranking_score": similarity + category_boost
        })

    results.sort(
        key=lambda item: item["_ranking_score"],
        reverse=True
    )

    for item in results:
        item.pop("_ranking_score")

    return results[:top_n]