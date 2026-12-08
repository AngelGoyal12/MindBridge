
from pathlib import Path
import joblib

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "spam_classifier.joblib"

model = joblib.load(MODEL_PATH)

test_cases = [
    "I am unable to access my university portal. Please help me.",
    "My hostel room has a water leakage problem.",
    "I have been receiving threatening messages from another student.",
    "My scholarship payment has not been credited.",
    "Win cash now! Claim your prize by clicking this link.",
    "Earn guaranteed money online with no investment.",
    "Buy followers and likes at a very cheap price.",
    "Congratulations! You have won a free gift voucher.",
    "I am feeling stressed and would like to speak with a counsellor.",
    "Please investigate the bullying happening in my hostel.",
]

probabilities = model.predict_proba(test_cases)
predictions = model.predict(test_cases)

for text, prediction, scores in zip(
    test_cases, predictions, probabilities
):
    confidence = max(scores) * 100

    print("\nComplaint:", text)
    print("Prediction:", prediction)
    print(f"Model confidence: {confidence:.2f}%")
