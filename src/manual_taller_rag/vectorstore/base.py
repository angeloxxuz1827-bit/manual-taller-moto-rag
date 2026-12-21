"""Puerto del vector store: contrato común para Chroma (V1) y futuros (Supabase)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from langchain_core.documents import Document


class VectorStorePort(ABC):
    """Índice vectorial de chunks con búsqueda MMR y indexado idempotente."""

    @abstractmethod
    def add_documents(self, documents: list[Document], ids: list[str]) -> None:
        """Añade (o actualiza) chunks por ID.

        **Idempotente** (RNF-03): un ID ya indexado se actualiza en sitio,
        nunca se duplica.
        """

    @abstractmethod
    def mmr_search(
        self, query: str, *, k: int, fetch_k: int, lambda_mult: float
    ) -> list[Document]:
        """Búsqueda MMR: relevancia con diversidad, hasta ``k`` resultados."""

    @abstractmethod
    def count(self) -> int:
        """Número de chunks indexados."""

    @abstractmethod
    def delete_all(self) -> None:
        """Borra el índice completo (reconstrucciones; p. ej. cambio de embeddings)."""
