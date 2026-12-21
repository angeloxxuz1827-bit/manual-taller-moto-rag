"""Tests del puerto y adaptador de embeddings (sin llamadas a AWS)."""

from __future__ import annotations

import pytest

from manual_taller_rag.embeddings.base import EmbeddingsPort
from manual_taller_rag.embeddings.bedrock_titan import BedrockTitanEmbeddings


class _ModeloFake:
    """Sustituto de ``BedrockEmbeddings``: vectores fijos, cuenta llamadas."""

    def __init__(self, dim: int = 4) -> None:
        self.dim = dim

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(t))] + [0.0] * (self.dim - 1) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0] + [0.0] * (self.dim - 1)


def test_bedrock_titan_cumple_el_puerto() -> None:
    # construir el cliente boto3 no hace red: seguro en tests
    emb = BedrockTitanEmbeddings(model_id="amazon.titan-embed-text-v2:0", region="us-east-2")
    assert isinstance(emb, EmbeddingsPort)


def test_bedrock_titan_delega_en_langchain(monkeypatch: pytest.MonkeyPatch) -> None:
    emb = BedrockTitanEmbeddings(model_id="x", region="us-fake-1", dimensions=4)
    monkeypatch.setattr(emb, "_modelo", _ModeloFake(dim=4))

    vectores = emb.embed_documents(["aaa", "b"])
    assert vectores == [[3.0, 0.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0]]

    consulta = emb.embed_query("hola")
    assert len(consulta) == 4
    assert consulta[0] == 1.0
