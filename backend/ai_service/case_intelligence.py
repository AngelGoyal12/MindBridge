
import re
from ai_service.spam_detection.detector import detect_spam
CATEGORY_DEPARTMENT_MAP = {
    "academic_support": "Academic",
    "emotional_support": "Counselling",
    "ragging_bullying": "Counselling",
}
HIGH_PRIORITY_KEYWORDS = {
    "threat", "threatened", "unsafe", "violence", "violent",
    "harassment", "ragging", "bullying", "assault", "abuse",
    "suicide", "self harm", "emergency", "urgent", "blackmail",
    "stalking", "discrimination",
}

LOW_PRIORITY_KEYWORDS = {
    "suggestion", "feedback", "improvement", "request",
    "general query", "information",
}

SPAM_PHRASES = {
    "buy followers",
    "win cash now",
    "click here to earn",
    "limited time offer",
    "get rich quick",
    "subscribe to my channel",
    "claim your free prize",
    "you have won",
    "congratulations you won",
    "earn money fast",
    "make money online",
    "work from home and earn",
    "double your money",
    "free gift",
    "cash prize",
    "act now",
    "click the link",
    "investment opportunity",
    "guaranteed returns",
    "no risk investment",
    "send money to claim",
    "claim your reward",
}


PROMOTIONAL_WORDS = {
    "earn", "cash", "prize", "winner",
    "investment", "profit", "reward",
    "followers", "giveaway", "claim",
}

CALL_TO_ACTION_WORDS = {
    "click", "claim", "subscribe",
    "buy", "send", "join", "register",
}

URL_PATTERN = re.compile(
    r"https?://|www\.",
    re.IGNORECASE
)



def analyze_case(
    title,
    description,
    submitted_category,
    model,
    vectorizer,
    provisioned_departments,
):
    text = f"{title} {description}".strip()
    normalized_text = re.sub(r"\s+", " ", text.lower())

    # 1. AI category prediction
    ai_category = None
    ai_confidence = 0.0

    try:
        features = vectorizer.transform([text])
        probabilities = model.predict_proba(features)[0]
        best_index = probabilities.argmax()

        ai_category = str(model.classes_[best_index])
        ai_confidence = float(probabilities[best_index])
    except Exception:
        pass

    # 2. Department recommendation
    recommended_department = recommend_department(
        ai_category,
        provisioned_departments,
    )

    # 3. Priority suggestion
    high_match = any(
        keyword in normalized_text
        for keyword in HIGH_PRIORITY_KEYWORDS
    )
    low_match = any(
        keyword in normalized_text
        for keyword in LOW_PRIORITY_KEYWORDS
    )

    if high_match:
        priority = "high"
    elif low_match:
        priority = "low"
    else:
        priority = "medium"

    # 4. Hybrid ML + rule-based spam detection
    spam_result = detect_spam(title, description)

    is_spam = spam_result["is_spam"]
    spam_confidence = spam_result["spam_confidence"]
    routing_status = spam_result["routing_status"]
    spam_review_reason = spam_result["ai_review_reason"]

    # 5. Human review reasons
    review_reasons = []

    if ai_category is None or ai_confidence < 0.70:
        review_reasons.append("Low AI category confidence")

    if (
        ai_category is not None
        and ai_category.casefold() != submitted_category.casefold()
        and ai_confidence >= 0.70
    ):
        review_reasons.append(
            "AI category differs from submitted category"
        )

    if spam_review_reason:
        review_reasons.append(spam_review_reason)

    if high_match:
        review_reasons.append("High-priority keywords detected")

    return {
        "ai_category": ai_category,
        "ai_confidence": round(ai_confidence, 4),
        "priority": priority,
        "is_spam": is_spam,
        "spam_confidence": spam_confidence,
        "routing_status": routing_status,
        "ai_review_reason": (
            "; ".join(review_reasons)
            if review_reasons else None
        ),
        "recommended_department": recommended_department,
    }


def recommend_department(ai_category, provisioned_departments):
    if not ai_category:
        return None

    recommended_name = CATEGORY_DEPARTMENT_MAP.get(ai_category)

    if not recommended_name:
        return None

    available_departments = {
        department.casefold(): department
        for department in provisioned_departments
    }

    return available_departments.get(recommended_name.casefold())
