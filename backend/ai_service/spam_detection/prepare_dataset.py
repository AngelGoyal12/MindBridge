
import csv
import re
from pathlib import Path
from collections import Counter, defaultdict

BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "dataset" / "spam_dataset.csv"
CLEANED_PATH = BASE_DIR / "dataset" / "spam_dataset_cleaned.csv"

VALID_LABELS = {"spam", "genuine"}


def normalize_text(text):
    text = text.lower().strip()
    text = re.sub(r"\s+", " ", text)
    return text


def prepare_dataset():
    if not DATASET_PATH.exists():
        print(f"Dataset not found: {DATASET_PATH}")
        return

    rows_by_text = defaultdict(set)
    valid_rows = []
    invalid_rows = 0

    with open(DATASET_PATH, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        if not reader.fieldnames or not {"text", "label"}.issubset(reader.fieldnames):
            print("CSV must contain these columns: text,label")
            return

        for row in reader:
            text = (row.get("text") or "").strip()
            label = (row.get("label") or "").strip().lower()

            if not text or label not in VALID_LABELS:
                invalid_rows += 1
                continue

            normalized = normalize_text(text)
            rows_by_text[normalized].add(label)
            valid_rows.append({
                "text": text,
                "label": label,
                "normalized": normalized
            })

    # Exclude conflicting duplicates instead of guessing their correct label.
    conflicting_texts = {
        text for text, labels in rows_by_text.items()
        if len(labels) > 1
    }

    seen = set()
    cleaned_rows = []

    for row in valid_rows:
        normalized = row["normalized"]

        if normalized in conflicting_texts or normalized in seen:
            continue

        seen.add(normalized)
        cleaned_rows.append({
            "text": row["text"],
            "label": row["label"]
        })

    with open(CLEANED_PATH, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["text", "label"])
        writer.writeheader()
        writer.writerows(cleaned_rows)

    counts = Counter(row["label"] for row in cleaned_rows)

    print("\nDataset validation completed")
    print("--------------------------------")
    print(f"Original rows: {len(valid_rows)}")
    print(f"Invalid rows: {invalid_rows}")
    print(f"Conflicting duplicate texts: {len(conflicting_texts)}")
    print(f"Clean unique rows: {len(cleaned_rows)}")
    print(f"Genuine examples: {counts['genuine']}")
    print(f"Spam examples: {counts['spam']}")
    print(f"\nCleaned dataset saved to:\n{CLEANED_PATH}")

    if counts["genuine"] < 100 or counts["spam"] < 100:
        print("\nWARNING: Dataset is too small for reliable model training.")
        print("Add more correctly labelled examples before training.")
    elif min(counts["genuine"], counts["spam"]) / max(counts["genuine"], counts["spam"]) < 0.5:
        print("\nWARNING: Dataset is imbalanced. Add examples to the smaller class.")
    else:
        print("\nBoth classes have a reasonable starting balance.")


if __name__ == "__main__":
    prepare_dataset()
