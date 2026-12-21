"""Tests del adaptador Chroma: idempotencia por ID y búsqueda MMR (RNF-03, RF-05).

Usa embeddings falsos deterministas y persistencia temporal (``tmp_path``):
no toca AWS ni el índice real del proyecto.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from langchain_core.documents import Document

from fakes import EmbeddingsFake

from manual_taller_rag.vectorstore.chroma import ChromaVectorStore


def _doc(contenido: str, page: int, kind: str, id: str) -> Document:
    return Document(
        page_content=contenido,
        metadata={"page": page, "kind": kind, "source": "manual.pdf", "chunk_index": 0},
        id=id,
    )


@pytest.fixture()
def store(tmp_path: Path) -> ChromaVectorStore:
    return ChromaVectorStore(persist_dir=tmp_path / ".chroma", embeddings=EmbeddingsFake())


def test_add_y_count(store: ChromaVectorStore) -> None:
    docs = [
        _doc("El huelgo de valvula se ajusta con llave especial.", 116, "text", "a"),
        _doc("| Pieza | Par |\n| --- | --- |\n| Perno | 5.5 |", 130, "table", "b"),
    ]
    store.add_documents(docs, ids=["a", "b"])
    assert store.count() == 2


def test_reingesta_mismo_id_no_duplica(store: ChromaVectorStore) -> None:
    """Criterio Fase 4: doble ingesta con IDs estables no duplica chunks."""
    docs = [_doc("Par de apriete del perno: 5.5 N.m.", 130, "table", "a")]
    store.add_documents(docs, ids=["a"])
    store.add_documents(docs, ids=["a"])  # re-ingesta idéntica
    assert store.count() == 1


def test_reingesta_actualiza_contenido_con_mismo_id(store: ChromaVectorStore) -> None:
    store.add_documents([_doc("version 1", 10, "text", "a")], ids=["a"])
    store.add_documents([_doc("version 2 con mas detalle", 10, "text", "a")], ids=["a"])
    assert store.count() == 1

    resultado = store.mmr_search("version 2 con mas detalle", k=1, fetch_k=2, lambda_mult=0.5)
    assert resultado
    assert "version 2" in resultado[0].page_content


def test_add_documents_rechaza_ids_desemparejados(store: ChromaVectorStore) -> None:
    with pytest.raises(ValueError, match="emparejar"):
        store.add_documents([_doc("x", 1, "text", "a")], ids=["a", "b"])


def test_mmr_search_devuelve_chunks_con_metadata(store: ChromaVectorStore) -> None:
    docs = [
        _doc("El filtro de aceite se cambia cada 5000 km.", 5, "text", "a"),
        _doc("La bujia NGK se sustituye cada 6000 km.", 9, "text", "b"),
        _doc("El liquido de frenos DOT4 se revisa cada ano.", 12, "text", "c"),
    ]
    store.add_documents(docs, ids=["a", "b", "c"])

    resultado = store.mmr_search(
        "cada cuanta distancia se cambia el filtro de aceite", k=2, fetch_k=3, lambda_mult=0.5
    )
    assert 1 <= len(resultado) <= 2
    assert "filtro de aceite" in resultado[0].page_content
    assert resultado[0].metadata["page"] in {5, 9, 12}


def test_delete_all_deja_el_store_operativo(store: ChromaVectorStore) -> None:
    store.add_documents([_doc("x", 1, "text", "a")], ids=["a"])
    store.delete_all()
    assert store.count() == 0

    # y sigue operativo para reindexar (riesgo conocido: cambio de embeddings)
    store.add_documents([_doc("y", 2, "text", "b")], ids=["b"])
    assert store.count() == 1


class _EmbeddingsConstantes:
    """Todos los vectores iguales: la búsqueda densa no distingue; decide BM25."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0]


def test_hibrido_rescata_codigo_que_la_busqueda_densa_no_distingue(tmp_path: Path) -> None:
    store = ChromaVectorStore(
        persist_dir=tmp_path / ".chroma", embeddings=_EmbeddingsConstantes()
    )
    docs = [
        _doc("El filtro de aceite se cambia cada 5000 km.", 5, "text", "a"),
        _doc(
            "DTC P0105 / P0107 (C13): comprobación del circuito de alimentación del sensor IAP.",
            74,
            "text",
            "c13",
        ),
        _doc("La bujía NGK se sustituye cada 6000 km.", 9, "text", "b"),
    ]
    store.add_documents(docs, ids=["a", "c13", "b"])

    resultado = store.mmr_search("¿Qué significa el DTC C13?", k=1, fetch_k=3, lambda_mult=0.85)

    assert resultado
    assert resultado[0].metadata["page"] == 74
    assert "C13" in resultado[0].page_content


def test_hibrido_invalida_indice_lexico_tras_anadir(tmp_path: Path) -> None:
    store = ChromaVectorStore(
        persist_dir=tmp_path / ".chroma", embeddings=_EmbeddingsConstantes()
    )
    store.add_documents([_doc("Cambio de aceite del motor.", 1, "text", "a")], ids=["a"])
    assert "C13" not in store.mmr_search("DTC C13", k=1, fetch_k=2, lambda_mult=0.85)[0].page_content

    store.add_documents(
        [_doc("DTC P0105 (C13): sensor IAP.", 74, "text", "c13")], ids=["c13"]
    )
    resultado = store.mmr_search("DTC C13", k=1, fetch_k=2, lambda_mult=0.85)
    assert "C13" in resultado[0].page_content


def test_hibrido_desactivable_vuelve_a_mmr_vectorial(tmp_path: Path) -> None:
    store = ChromaVectorStore(
        persist_dir=tmp_path / ".chroma",
        embeddings=EmbeddingsFake(),
        hybrid_search=False,
    )
    docs = [
        _doc("El filtro de aceite se cambia cada 5000 km.", 5, "text", "a"),
        _doc("La bujía NGK se sustituye cada 6000 km.", 9, "text", "b"),
    ]
    store.add_documents(docs, ids=["a", "b"])
    resultado = store.mmr_search("filtro de aceite", k=1, fetch_k=2, lambda_mult=0.85)
    assert resultado
    assert "filtro de aceite" in resultado[0].page_content


def test_config_hybrid_search_se_configura_por_entorno(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from manual_taller_rag.config import Settings

    monkeypatch.delenv("HYBRID_SEARCH", raising=False)
    assert Settings().hybrid_search is True
    monkeypatch.setenv("HYBRID_SEARCH", "false")
    assert Settings().hybrid_search is False
