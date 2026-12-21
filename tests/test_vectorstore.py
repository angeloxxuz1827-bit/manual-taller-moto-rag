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
