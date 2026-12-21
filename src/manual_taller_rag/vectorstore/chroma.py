"""Adaptador del vector store: ChromaDB local persistente en disco.

- Persistencia en ``CHROMA_PERSIST_DIR`` (``.chroma/``, fuera del repo).
- Recibe un :class:`~manual_taller_rag.embeddings.base.EmbeddingsPort` y lo
  adapta a la interfaz de LangChain con un *shim* interno.
- ``add_documents`` hace **upsert** por ID contra la colección de chromadb:
  re-ingerir con los IDs estables del chunker no duplica chunks (RNF-03).
- Búsqueda **híbrida** (D-13): vectorial (embedding de la consulta) + léxica
  BM25 sobre todos los chunks, fusionadas con Reciprocal Rank Fusion (RRF) y
  seleccionadas con MMR. ``HYBRID_SEARCH=false`` vuelve a solo vectorial.

Nota: se accede a ``Chroma._collection`` (API interna de ``langchain-chroma``);
aceptable porque la dependencia está **fijada** en ``requirements.txt`` y los
tests de idempotencia y búsqueda blindan el comportamiento.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Sequence

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from manual_taller_rag.embeddings.base import EmbeddingsPort
from manual_taller_rag.retrieval.bm25 import BM25Index
from manual_taller_rag.vectorstore.base import VectorStorePort

#: Constante estándar de Reciprocal Rank Fusion.
_RRF_K = 60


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
        hybrid_search: bool = True,
    ) -> None:
        self._persist_dir = Path(persist_dir)
        self._embeddings = embeddings
        self._nombre = collection_name
        self._hybrid = hybrid_search
        self._bm25: BM25Index | None = None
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
        self._bm25 = None  # el índice léxico se reconstruirá en la próxima búsqueda

    def count(self) -> int:
        return self._chroma._collection.count()  # noqa: SLF001 — idem

    def delete_all(self) -> None:
        """Borra la colección y la recrea vacía para poder reindexar."""
        self._chroma.delete_collection()
        self._chroma = self._abrir()
        self._bm25 = None

    # -- búsqueda -------------------------------------------------------
    def mmr_search(
        self, query: str, *, k: int, fetch_k: int, lambda_mult: float
    ) -> list[Document]:
        if not self._hybrid:
            return self._chroma.max_marginal_relevance_search(
                query, k=k, fetch_k=fetch_k, lambda_mult=lambda_mult
            )
        return self._hybrid_search(query, k=k, fetch_k=fetch_k, lambda_mult=lambda_mult)

    def _indice_bm25(self) -> BM25Index:
        if self._bm25 is None:
            datos = self._chroma._collection.get(include=["documents"])  # noqa: SLF001
            ids = list(datos.get("ids") or [])
            docs = [d or "" for d in (datos.get("documents") or [])]
            self._bm25 = BM25Index(ids, docs)
        return self._bm25

    def _hybrid_search(
        self, query: str, *, k: int, fetch_k: int, lambda_mult: float
    ) -> list[Document]:
        total = self.count()
        if total == 0 or k <= 0:
            return []

        vector_consulta = self._embeddings.embed_query(query)

        # 1) Candidatos densos (Chroma devuelve ya ordenados por distancia)
        n_densos = max(1, min(fetch_k, total))
        resultado = self._chroma._collection.query(  # noqa: SLF001
            query_embeddings=[vector_consulta],
            n_results=n_densos,
            include=["documents", "metadatas", "distances"],
        )
        ids_densos = list((resultado.get("ids") or [[]])[0])

        # 2) Candidatos léxicos (BM25 sobre todos los chunks)
        ids_lex = [doc_id for doc_id, _ in self._indice_bm25().search(query, k=fetch_k)]

        # 3) Fusión RRF
        puntajes: dict[str, float] = {}
        for rango, doc_id in enumerate(ids_densos, start=1):
            puntajes[doc_id] = puntajes.get(doc_id, 0.0) + 1.0 / (_RRF_K + rango)
        for rango, doc_id in enumerate(ids_lex, start=1):
            puntajes[doc_id] = puntajes.get(doc_id, 0.0) + 1.0 / (_RRF_K + rango)
        if not puntajes:
            return []

        # 4) Traer documentos, metadatos y embeddings ya guardados de los candidatos
        candidatos = sorted(puntajes, key=lambda doc_id: (-puntajes[doc_id], doc_id))
        datos = self._chroma._collection.get(  # noqa: SLF001
            ids=candidatos,
            include=["documents", "metadatas", "embeddings"],
        )
        ids_dat = list(datos.get("ids") or [])
        docs = {
            i: (d or "") for i, d in zip(ids_dat, datos.get("documents") or [])
        }
        metas = {
            i: (m or {}) for i, m in zip(ids_dat, datos.get("metadatas") or [])
        }
        embeddings_dat = datos.get("embeddings")
        if embeddings_dat is None:
            embeddings_dat = []
        vectores = {
            i: [float(x) for x in v] for i, v in zip(ids_dat, embeddings_dat)
        }
        candidatos = [i for i in candidatos if i in docs and i in vectores]
        max_puntaje = max(puntajes.values()) or 1.0
        relevancias = {i: puntajes[i] / max_puntaje for i in candidatos}

        # 5) MMR sobre los candidatos fusionados (relevancia híbrida + diversidad)
        return self._mmr(
            candidatos,
            docs,
            metas,
            vectores,
            relevancias,
            k=k,
            lambda_mult=lambda_mult,
        )

    @staticmethod
    def _coseno(a: Sequence[float], b: Sequence[float]) -> float:
        producto = sum(float(x) * float(y) for x, y in zip(a, b))
        norma_a = math.sqrt(sum(float(x) * float(x) for x in a))
        norma_b = math.sqrt(sum(float(y) * float(y) for y in b))
        if norma_a == 0.0 or norma_b == 0.0:
            return 0.0
        return producto / (norma_a * norma_b)

    def _mmr(
        self,
        ids: list[str],
        docs: dict[str, str],
        metas: dict[str, dict[str, Any]],
        vectores: dict[str, list[float]],
        relevancias: dict[str, float],
        *,
        k: int,
        lambda_mult: float,
    ) -> list[Document]:
        restantes = list(ids)
        seleccionados: list[str] = []
        while restantes and len(seleccionados) < k:
            mejor_id: str | None = None
            mejor_puntaje = -math.inf
            for candidato in restantes:
                # Relevancia con la consulta = puntuación RRF normalizada (0..1)
                relevancia = relevancias[candidato]
                if seleccionados:
                    max_sim = max(
                        self._coseno(vectores[candidato], vectores[s]) for s in seleccionados
                    )
                    puntaje = lambda_mult * relevancia - (1 - lambda_mult) * max_sim
                else:
                    puntaje = lambda_mult * relevancia
                if puntaje > mejor_puntaje or (
                    puntaje == mejor_puntaje and (mejor_id is None or candidato < mejor_id)
                ):
                    mejor_puntaje = puntaje
                    mejor_id = candidato
            if mejor_id is None:
                break
            seleccionados.append(mejor_id)
            restantes.remove(mejor_id)

        return [
            Document(page_content=docs[i], metadata=metas[i], id=i) for i in seleccionados
        ]
