"""Dobles de prueba compartidos por los tests: embeddings deterministas sin AWS."""

from __future__ import annotations

import hashlib

from manual_taller_rag.embeddings.base import EmbeddingsPort


class EmbeddingsFake(EmbeddingsPort):
    """Vectores deterministas tipo bolsa de palabras (64 dims).

    Textos que comparten palabras caen cerca en el espacio vectorial:
    similitud suficiente para probar retrieval/MMR sin llamar a AWS.
    """

    DIM = 64

    def _vector(self, texto: str) -> list[float]:
        vector = [0.0] * self.DIM
        for palabra in texto.lower().split():
            indice = int(hashlib.sha256(palabra.encode("utf-8")).hexdigest()[:8], 16) % self.DIM
            vector[indice] += 1.0
        norma = sum(x * x for x in vector) ** 0.5 or 1.0
        return [x / norma for x in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)
