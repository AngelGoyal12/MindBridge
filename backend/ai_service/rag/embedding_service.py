
import os
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer

load_dotenv()

MODEL_NAME = "all-MiniLM-L6-v2"

HF_TOKEN = os.getenv("HF_TOKEN")

embedding_model = SentenceTransformer(
    MODEL_NAME,
    token=HF_TOKEN
)


def generate_embeddings(texts: list[str]):
    embeddings = embedding_model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=False
    )

    return embeddings
