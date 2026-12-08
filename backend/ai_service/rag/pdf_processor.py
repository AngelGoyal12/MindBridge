
import os
import requests
import pymupdf
from dotenv import load_dotenv

load_dotenv()

OCR_API_KEY = os.getenv("OCR_SPACE_API_KEY")
OCR_API_URL = "https://api.ocr.space/parse/image"


def extract_text_from_pdf(pdf_path: str):
    """
    Extract text from normal PDFs.
    If a PDF page has no selectable text, use OCR.space.
    """

    document = pymupdf.open(pdf_path)
    extracted_pages = []

    try:
        for page_number, page in enumerate(document, start=1):
            text = page.get_text("text").strip()

            # Use OCR only when the page has no extractable text
            if not text:
                if not OCR_API_KEY:
                    print("OCR API key missing. Skipping scanned page.")
                    continue

                print(f"Running OCR on page {page_number}...")

                pixmap = page.get_pixmap(dpi=150)
                image_bytes = pixmap.tobytes("png")

                response = requests.post(
                    OCR_API_URL,
                    files={
                        "file": (
                            f"page_{page_number}.png",
                            image_bytes,
                            "image/png"
                        )
                    },
                    data={
                        "apikey": OCR_API_KEY,
                        "language": "eng",
                        "isOverlayRequired": False
                    },
                    timeout=120
                )

                response.raise_for_status()
                result = response.json()

                if result.get("IsErroredOnProcessing"):
                    print("OCR error:", result.get("ErrorMessage"))
                    continue

                parsed_results = result.get("ParsedResults", [])

                if parsed_results:
                    text = parsed_results[0].get(
                        "ParsedText", ""
                    ).strip()

            if text:
                extracted_pages.append({
                    "page": page_number,
                    "text": text
                })

    finally:
        document.close()

    return extracted_pages
