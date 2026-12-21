"""Adaptador de embeddings: servidor Ollama (hp) vía ``langchain-ollama``.

- Modelo por defecto: ``bge-m3`` (multilingüe, 1024 dimensiones, 8192 tokens
  de contexto). Cambiar de modelo obliga a reindexar todo el índice.
- ``embed_documents`` envía los textos en lotes para no saturar peticiones
  grandes contra Ollama.
- El adaptador no gestiona secretos: Ollama en hp escucha en la IP de
  Tailscale (``http://100.98.68.66:11434``).
"""

from __future__ import annotations

from langchain_ollama import OllamaEmbeddings

from manual_taller_rag.embeddings.base import EmbeddingsPort


class OllamaEmbeddingsAdapter(EmbeddingsPort):
    """Embeddings contra un servidor Ollama externo (bge-m3, 1024d)."""

    def __init__(self, *, base_url: str, model: str, batch_size: int = 64) -> None:
        self._modelo = OllamaEmbeddings(base_url=base_url, model=model)
        self._batch_size = max(1, batch_size)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectores: list[list[float]] = []
        for i in range(0, len(texts), self._batch_size):
            lote = texts[i : i + self._batch_size]
            vectores.extend(self._modelo.embed_documents(lote))
        return vectores

    def embed_query(self, text: str) -> list[float]:
        return self._modelo.embed_query(text)
