"""Puerto de embeddings: interfaz común a los adaptadores de proveedor.

El resto del proyecto depende sólo de este contrato; el adaptador concreto
(Bedrock Titan v2) se elige en ``config.py`` mediante variables de entorno.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class EmbeddingsPort(ABC):
    """Cálculo de vectores para documentos (indexar) y consultas (buscar)."""

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Vectoriza un lote de textos; un vector por texto, mismo orden."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Vectoriza la consulta del usuario (mismo espacio que los documentos)."""
