"""Adaptador del vector store: ChromaDB local persistente en disco.

- Persistencia en ``CHROMA_PERSIST_DIR`` (``.chroma/``, fuera del repo).
- Recibe un :class:`~manual_taller_rag.embeddings.base.EmbeddingsPort` y lo
  adapta a la interfaz de LangChain con un *shim* interno: este módulo es el
  único que sabe que Chroma quiere un ``Embeddings`` de LangChain.
- ``add_documents`` hace **upsert** por ID contra la colección de chromadb:
  re-ingerir con los IDs estables del chunker no duplica chunks (RNF-03).

Nota: se accede a ``Chroma._collection`` (API interna de ``langchain-chroma``);
aceptable porque la dependencia está **fijada** en ``requirements.txt`` y los
tests de idempotencia blindan el comportamiento.
"""

from __future__ import annotations

from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from manual_taller_rag.embeddings.base import EmbeddingsPort
from manual_taller_rag.vectorstore.base import VectorStorePort


class _ShimEmbeddings(Embeddings):
    """Traduce nuestro puerto de embeddings a la interfaz que exige LangChain."""

    def __init__(self, puerto: EmbeddingsPort) -> None:
        self._puerto = puerto

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._puerto.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._puerto.embed_query(text)


class ChromaVectorStore(VectorStorePort):
    """Chroma persistido en disco (vector store V1 del proyecto)."""

    def __init__(
        self,
        *,
        persist_dir: Path,
        embeddings: EmbeddingsPort,
        collection_name: str = "manual_taller",
    ) -> None:
        self._persist_dir = Path(persist_dir)
        self._embeddings = embeddings
        self._nombre = collection_name
        self._chroma = self._abrir()

    def _abrir(self) -> Chroma:
        return Chroma(
            collection_name=self._nombre,
            embedding_function=_ShimEmbeddings(self._embeddings),
            persist_directory=str(self._persist_dir),
        )

    def add_documents(self, documents: list[Document], ids: list[str]) -> None:
        if len(documents) != len(ids):
            raise ValueError(
                f"documentos ({len(documents)}) e ids ({len(ids)}) deben emparejar"
            )
        vectores = self._embeddings.embed_documents([d.page_content for d in documents])
        self._chroma._collection.upsert(  # noqa: SLF001 — versión fijada, ver docstring
            ids=ids,
            documents=[d.page_content for d in documents],
            metadatas=[d.metadata for d in documents],
            embeddings=vectores,
        )

    def mmr_search(
        self, query: str, *, k: int, fetch_k: int, lambda_mult: float
    ) -> list[Document]:
        return self._chroma.max_marginal_relevance_search(
            query, k=k, fetch_k=fetch_k, lambda_mult=lambda_mult
        )

    def count(self) -> int:
        return self._chroma._collection.count()  # noqa: SLF001 — idem

    def delete_all(self) -> None:
        """Borra la colección y la recrea vacía para poder reindexar."""
        self._chroma.delete_collection()
        self._chroma = self._abrir()
