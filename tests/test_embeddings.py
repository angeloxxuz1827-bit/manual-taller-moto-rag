"""Tests del puerto y adaptador de embeddings (sin llamadas a AWS)."""

from __future__ import annotations

import pytest

from manual_taller_rag.config import Settings, get_embeddings
from manual_taller_rag.embeddings.base import EmbeddingsPort
from manual_taller_rag.embeddings.bedrock_titan import BedrockTitanEmbeddings
from manual_taller_rag.embeddings.ollama import OllamaEmbeddingsAdapter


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


class _ModeloFakeOllama:
    """Sustituto de ``OllamaEmbeddings``: registra lotes y devuelve vectores fijos."""

    def __init__(self) -> None:
        self.lotes: list[list[str]] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.lotes.append(list(texts))
        return [[float(len(t)), float(len(t))] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text)), 0.0]


def test_ollama_adapter_lotea_y_delega() -> None:
    adapter = OllamaEmbeddingsAdapter(
        base_url="http://localhost:11434", model="bge-m3", batch_size=2
    )
    fake = _ModeloFakeOllama()
    adapter._modelo = fake  # type: ignore[assignment]

    vectores = adapter.embed_documents(["a", "bb", "ccc"])

    assert fake.lotes == [["a", "bb"], ["ccc"]]
    assert vectores == [[1.0, 1.0], [2.0, 2.0], [3.0, 3.0]]
    assert adapter.embed_query("hola") == [4.0, 0.0]


def test_ollama_adapter_por_defecto_en_cpu() -> None:
    """Por defecto el embedding va en CPU para convivir con el LLM en la GPU."""
    adapter = OllamaEmbeddingsAdapter(base_url="http://localhost:11434", model="bge-m3")
    assert adapter._modelo._default_params["num_gpu"] == 0  # type: ignore[attr-defined]


def test_config_elige_proveedor_ollama() -> None:
    emb = get_embeddings(Settings(embeddings_provider="ollama"))
    assert isinstance(emb, OllamaEmbeddingsAdapter)


def test_config_elige_proveedor_bedrock() -> None:
    emb = get_embeddings(Settings(embeddings_provider="bedrock"))
    assert isinstance(emb, BedrockTitanEmbeddings)


def test_config_rechaza_proveedor_desconocido() -> None:
    with pytest.raises(ValueError, match="EMBEDDINGS_PROVIDER"):
        get_embeddings(Settings(embeddings_provider="otro"))
