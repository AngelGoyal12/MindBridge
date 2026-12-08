
import faiss
import numpy as np


class VectorStore:

    def __init__(self, dimension=384):
        self.index = faiss.IndexFlatIP(dimension)
        self.documents = []

    def add_documents(self, chunks, embeddings):
        embeddings = np.asarray(
            embeddings,
            dtype="float32"
        )

        self.index.add(embeddings)
        self.documents.extend(chunks)

    def search(self, query_embedding, top_k=3):

        if self.index.ntotal == 0:
            return []

        query_embedding = np.asarray(
            [query_embedding],
            dtype="float32"
        )

        scores, indices = self.index.search(
            query_embedding,
            min(top_k, self.index.ntotal)
        )

        results = []

        for score, index in zip(scores[0], indices[0]):
            if index == -1:
                continue

            document = self.documents[index]

            results.append({
                "text": document["text"],
                "page": document["page"],
                "source": document.get("source", "Unknown document"),
                "score": float(score)
            })

        return results
