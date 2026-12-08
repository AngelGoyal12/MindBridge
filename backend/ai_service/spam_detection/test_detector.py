
from detector import detect_spam

test_cases = [
    {
        "title": "Hostel maintenance",
        "description": "My hostel room has a water leakage problem.",
        "expected": "genuine",
    },
    {
        "title": "Bullying complaint",
        "description": "I have been receiving threatening messages from another student.",
        "expected": "genuine",
    },
    {
        "title": "Emotional support",
        "description": "I am feeling stressed and would like to speak with a counsellor.",
        "expected": "genuine",
    },
    {
        "title": "Financial assistance",
        "description": "I am facing financial difficulties and need assistance with my fee payment.",
        "expected": "genuine",
    },
    {
        "title": "Cash prize",
        "description": "Win cash now! Claim your prize today by clicking this link.",
        "expected": "spam",
    },
    {
        "title": "Online earning",
        "description": "Earn guaranteed money online with no investment.",
        "expected": "spam",
    },
    {
        "title": "Followers promotion",
        "description": "Buy followers and likes at a very cheap price.",
        "expected": "spam",
    },
    {
        "title": "Fake gift voucher",
        "description": "Congratulations! You have won a free gift voucher.",
        "expected": "spam",
    },
    {
        "title": "Suspicious link",
        "description": "Verify your account now at http://bit.ly/claim-reward.",
        "expected": "spam",
    },
    {
        "title": "Repeated junk",
        "description": "Offer offer offer offer offer. Claim your bonus now.",
        "expected": "spam",
    },


    {
        "title": "Scholarship information",
        "description": "Please help me understand the scholarship application process.",
        "expected": "genuine"
    },
    {
        "title": "Hostel safety issue",
        "description": "There is a serious safety issue in my hostel corridor. Please investigate.",
        "expected": "genuine"
    },
    {
        "title": "Fake lottery",
        "description": "Congratulations! You won a lottery. Pay a registration fee to claim your cash prize.",
        "expected": "spam"
    },
    {
        "title": "Account promotion",
        "description": "Buy followers and likes to grow your social media account instantly.",
        "expected": "spam"
    },
    {
        "title": "Repeated promotional message",
        "description": "Win win win cash cash cash now now now.",
        "expected": "spam"
    },
    {
        "title": "Academic complaint",
        "description": "My professor has not uploaded the internal assessment marks.",
        "expected": "genuine"
    },

]

for case in test_cases:
    result = detect_spam(
        case["title"],
        case["description"],
    )

    predicted = "spam" if result["is_spam"] else "genuine/review"

    print("\n" + "=" * 55)
    print("Complaint:", case["title"])
    print("Expected:", case["expected"])
    print("Predicted:", predicted)
    print("ML spam probability:", result["ml_spam_probability"])
    print("Rule score:", result["rule_score"])
    print("Quarantined:", result["is_spam"])
    print("Reason:", result["ai_review_reason"])
