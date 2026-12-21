"""Tests del retriever MMR: inyecta los parámetros de config al puerto."""

from __future__ import annotations

from langchain_core.documents import Document
import pytest

from manual_taller_rag.config import Settings
from manual_taller_rag.retrieval.retriever import MMRRetriever
from manual_taller_rag.vectorstore.base import VectorStorePort


class _StoreFake(VectorStorePort):
    """Registra la última búsqueda; devuelve un chunk fijo."""

    def __init__(self) -> None:
        self.ultima: dict[str, object] = {}

    def add_documents(self, documents, ids):  # type: ignore[override]
        raise AssertionError("no se usa en estos tests")

    def mmr_search(self, query, *, k, fetch_k, lambda_mult):  # type: ignore[override]
        self.ultima = {
            "query": query,
            "k": k,
            "fetch_k": fetch_k,
            "lambda_mult": lambda_mult,
        }
        return [Document(page_content="chunk", metadata={"page": 1, "kind": "text"})]

    def count(self) -> int:
        return 0

    def delete_all(self) -> None:
        pass


def test_config_default_lambda_prioriza_relevancia(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MMR_LAMBDA_MULT", raising=False)
    assert Settings().mmr_lambda_mult == 0.85


def test_retriever_inyecta_parametros_del_config() -> None:
    store = _StoreFake()
    retriever = MMRRetriever(store, k=6, fetch_k=20, lambda_mult=0.5)

    docs = retriever.retrieve("que par de apriete lleva el perno")

    assert docs
    assert store.ultima == {
        "query": "que par de apriete lleva el perno",
        "k": 6,
        "fetch_k": 20,
        "lambda_mult": 0.5,
    }
