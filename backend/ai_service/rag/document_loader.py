
import os
from pathlib import Path
import pickle
import faiss

from .pdf_processor import extract_text_from_pdf
from .text_chunker import split_into_chunks
from .embedding_service import generate_embeddings
from .vector_store import VectorStore


BACKEND_DIR = Path(__file__).resolve().parents[2]
DOCUMENT_DIR = Path(
    os.getenv("MINDBRIDGE_RAG_DOCUMENTS_DIR", BACKEND_DIR / "rag_documents")
)
CACHE_DIR = Path(
    os.getenv("MINDBRIDGE_RAG_CACHE_DIR", BACKEND_DIR / "rag_cache")
)


def build_knowledge_base():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    index_path = CACHE_DIR / "faiss.index"
    chunks_path = CACHE_DIR / "chunks.pkl"

    # Load saved knowledge base if available
    if index_path.exists() and chunks_path.exists():
        print("Loading saved RAG knowledge base...")

        vector_store = VectorStore()
        vector_store.index = faiss.read_index(str(index_path))

        with open(chunks_path, "rb") as file:
            vector_store.documents = pickle.load(file)

        return vector_store

    # First-time PDF processing
    print("Building RAG knowledge base for the first time...")

    all_chunks = []
    pdf_files = list(DOCUMENT_DIR.glob("*.pdf"))

    print("PDF FILES LOADED:", [pdf.name for pdf in pdf_files])

    if not pdf_files:
        raise ValueError(f"No PDF documents found in {DOCUMENT_DIR}")

    for pdf_file in pdf_files:
        pages = extract_text_from_pdf(str(pdf_file))
        chunks = split_into_chunks(pages)

        for chunk in chunks:
            chunk["source"] = pdf_file.name

        all_chunks.extend(chunks)

    if not all_chunks:
        raise ValueError("No readable text found in PDF documents")

    texts = [chunk["text"] for chunk in all_chunks]
    embeddings = generate_embeddings(texts)

    vector_store = VectorStore()
    vector_store.add_documents(all_chunks, embeddings)

    # Save index and document chunks
    faiss.write_index(vector_store.index, str(index_path))

    with open(chunks_path, "wb") as file:
        pickle.dump(vector_store.documents, file)

    print("RAG knowledge base saved successfully!")

    return vector_store
