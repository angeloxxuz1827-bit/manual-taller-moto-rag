"""Retrieval MMR sobre el puerto del vector store (RF-05).

Los parámetros (``k``, ``fetch_k``, ``lambda_mult``) se inyectan desde
``Settings``; esta clase no lee configuración.
"""

from __future__ import annotations

from langchain_core.documents import Document

from manual_taller_rag.vectorstore.base import VectorStorePort


class MMRRetriever:
    """Recupera los chunks más relevantes y diversos para una pregunta."""

    def __init__(
        self, store: VectorStorePort, *, k: int, fetch_k: int, lambda_mult: float
    ) -> None:
        self._store = store
        self._k = k
        self._fetch_k = fetch_k
        self._lambda_mult = lambda_mult

    def retrieve(self, query: str) -> list[Document]:
        """Devuelve hasta ``k`` chunks (relevancia + diversidad, MMR)."""
        return self._store.mmr_search(
            query, k=self._k, fetch_k=self._fetch_k, lambda_mult=self._lambda_mult
        )
