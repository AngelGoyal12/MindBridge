
import re
from pathlib import Path

import joblib

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "spam_classifier.joblib"

spam_model = joblib.load(MODEL_PATH)

SPAM_PHRASES = [
    "win cash now",
    "buy followers",
    "buy subscribers",
    "claim your prize",
    "you have won",
    "earn money fast",
    "earn guaranteed money",
    "guaranteed money",
    "guaranteed returns",
    "no investment required",
    "no investment",
    "limited time offer",
    "double your money",
    "free gift voucher",
    "click here to earn",
    "pay a registration fee",
    "claim now",
    "cheap followers",
    "buy likes",
    "free gift",
]

PROMOTIONAL_KEYWORDS = [
    "winner",
    "cash prize",
    "bonus rewards",
    "cheap followers",
    "guaranteed profit",
    "free gift",
    "investment scheme",
    "buy subscribers",
    "buy followers",
    "buy likes",
    "earn money",
    "registration fee",
]

def detect_spam(title, description):
    text = f"{title} {description}".strip()
    normalized_text = re.sub(r"\s+", " ", text.lower())

    probabilities = spam_model.predict_proba([text])[0]
    classes = list(spam_model.classes_)

    spam_index = classes.index("spam")
    ml_spam_probability = float(probabilities[spam_index])

    matched_phrases = [
        phrase for phrase in SPAM_PHRASES
        if phrase in normalized_text
    ]

    matched_keywords = [
        keyword for keyword in PROMOTIONAL_KEYWORDS
        if keyword in normalized_text
    ]

    suspicious_urls = re.findall(
        r"(?:https?://|www\.)[^\s]+",
        normalized_text
    )

    short_link_domains = [
        "bit.ly",
        "tinyurl.com",
        "cutt.ly",
        "rb.gy",
    ]

    suspicious_links = [
        url for url in suspicious_urls
        if any(domain in url for domain in short_link_domains)
    ]

    repeated_words = re.findall(
        r"\b(\w+)(?:\s+\1){2,}\b",
        normalized_text
    )

    rule_score = 0

    if matched_phrases:
        rule_score += 2

    if suspicious_links:
        rule_score += 2

    if len(matched_keywords) >= 2:
        rule_score += 1

    if repeated_words:
        rule_score += 1

    strong_ml_signal = ml_spam_probability >= 0.75
    strong_rule_signal = rule_score >= 2

    is_spam = strong_ml_signal and strong_rule_signal

    reasons = []

    if ml_spam_probability >= 0.50:
        reasons.append("ML model detected spam-like language")

    if matched_phrases:
        reasons.append("Known promotional or scam phrase detected")

    if suspicious_links:
        reasons.append("Suspicious short-link domain detected")

    if repeated_words:
        reasons.append("Repeated words detected")

    if rule_score > 0 and not is_spam:
        reasons.append("Rule-based spam indicators require review")

    return {
        "is_spam": is_spam,
        "spam_confidence": round(ml_spam_probability, 4),
        "ml_spam_probability": round(ml_spam_probability, 4),
        "rule_score": rule_score,
        "routing_status": (
            "quarantined" if is_spam else "pending_review"
        ),
        "ai_review_reason": (
            "; ".join(reasons) if reasons else None
        ),
    }


