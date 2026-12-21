"""Tests de generación (prompt/contexto) y de la cadena RAG con dobles."""

from __future__ import annotations

from typing import Any

from langchain_core.documents import Document

from manual_taller_rag.generation.llm import construir_llm, construir_llm_ollama
from manual_taller_rag.generation.prompts import construir_contexto
from manual_taller_rag.rag import ManualTallerRAG, RespuestaRAG


class _RetrieverFalso:
    """Devuelve chunks fijos sin tocar el vector store."""

    def __init__(self, docs: list[Document]) -> None:
        self._docs = docs

    def retrieve(self, query: str) -> list[Document]:
        return self._docs


class _LLMFalso:
    """Registra el prompt recibido; responde con un texto fijo."""

    def __init__(self) -> None:
        self.recibido: Any = None

    def invoke(self, prompt: Any) -> Any:
        self.recibido = prompt

        class _Respuesta:
            content = "El perno se aprieta a 5.5 N.m (p. 130)."

        return _Respuesta()


def _chunk_prueba() -> Document:
    return Document(
        page_content="Perno de la cubierta: 5.5 N.m.", metadata={"page": 130, "kind": "table"}
    )


def test_construir_contexto_cita_paginas_y_tipos() -> None:
    docs = [
        _chunk_prueba(),
        Document(page_content="Ajuste del huelgo.", metadata={"page": 116, "kind": "text"}),
    ]
    contexto = construir_contexto(docs)
    # Se ordena por página (orden del manual) para mantener contiguos los pasos
    assert "[Fragmento 1 — página 116 (texto)]" in contexto
    assert "[Fragmento 2 — página 130 (tabla)]" in contexto
    assert contexto.index("página 116") < contexto.index("página 130")
    assert "Perno de la cubierta: 5.5 N.m." in contexto


def test_construir_contexto_fusiona_cabecera_de_unidades_en_tablas() -> None:
    tabla = "\n".join(
        [
            "| Pieza a apretar | Par de apriete |  |  | Note |",
            "| --- | --- | --- | --- | --- |",
            "|  | N·m | kgf-m | lbf-ft |  |",
            "| Sensor HO2 | 25 | 2.5 | 18.5 | ver 1C-5 |",
        ]
    )
    doc = Document(page_content=tabla, metadata={"page": 130, "kind": "table"})

    contexto = construir_contexto([doc])

    assert (
        "| Pieza a apretar | Par de apriete (N·m) | Par de apriete (kgf-m) "
        "| Par de apriete (lbf-ft) | Note |" in contexto
    )
    assert "| Sensor HO2 | 25 | 2.5 | 18.5 | ver 1C-5 |" in contexto
    assert "|  | N·m |" not in contexto


def test_construir_contexto_convierte_referencias_internas() -> None:
    doc = Document(
        page_content="| Sensor HO2 | 25 | 2.5 | 18.5 | →(Página 1C-7) |",
        metadata={"page": 130, "kind": "table"},
    )
    contexto = construir_contexto([doc])
    assert "(ver 1C-7)" in contexto
    assert "Página 1C-7" not in contexto


def test_construir_contexto_elimina_filas_vacias_en_tablas() -> None:
    tabla = "| Col | Val |\n| --- | --- |\n|  |  |\n| A | 1 |\n|  |  |"
    doc = Document(page_content=tabla, metadata={"page": 1, "kind": "table"})
    filas = [l for l in construir_contexto([doc]).splitlines() if l.startswith("|")]
    assert filas == ["| Col | Val |", "| --- | --- |", "| A | 1 |"]


def test_construir_contexto_respeta_pipes_escapados_en_tablas() -> None:
    tabla = "| Pieza | Nota |\n| --- | --- |\n| A\\|B | ok |"
    doc = Document(page_content=tabla, metadata={"page": 1, "kind": "table"})

    assert "A\\|B" in construir_contexto([doc])


def test_construir_llm_fija_el_modelo() -> None:
    # construir el cliente boto3 no hace red: seguro en tests
    llm = construir_llm(
        model_id="anthropic.claude-haiku-4-5-20251001-v1:0", region="us-east-2"
    )
    assert llm.model_id == "anthropic.claude-haiku-4-5-20251001-v1:0"  # type: ignore[attr-defined]


def test_construir_llm_ollama_fija_modelo() -> None:
    llm = construir_llm_ollama(
        base_url="http://100.98.68.66:11434", model="qwen2.5:3b", num_ctx=8192
    )
    assert llm.model == "qwen2.5:3b"  # type: ignore[attr-defined]
    assert llm.base_url == "http://100.98.68.66:11434"  # type: ignore[attr-defined]
    assert llm.num_ctx == 8192  # type: ignore[attr-defined]


def test_rag_answer_con_citas_y_fuentes() -> None:
    docs = [_chunk_prueba()]
    llm = _LLMFalso()
    rag = ManualTallerRAG(_RetrieverFalso(docs), llm)  # type: ignore[arg-type]

    respuesta = rag.answer("que par de apriete lleva el perno de la cubierta")

    assert isinstance(respuesta, RespuestaRAG)
    assert "5.5 N.m" in respuesta.answer
    assert respuesta.chunks == docs
    # el prompt llegó con el contexto serializado y la pregunta
    mensaje = llm.recibido.to_messages()[-1].content
    assert "página 130" in mensaje
    assert "que par de apriete lleva el perno de la cubierta" in mensaje


def test_rag_answer_sin_chunks_no_llama_al_llm() -> None:
    llm = _LLMFalso()
    rag = ManualTallerRAG(_RetrieverFalso([]), llm)  # type: ignore[arg-type]

    respuesta = rag.answer("pregunta sin contexto")

    assert "No encontré" in respuesta.answer
    assert respuesta.chunks == []
    assert llm.recibido is None


def test_rag_search_solo_recupera_sin_llm() -> None:
    docs = [_chunk_prueba()]
    llm = _LLMFalso()
    rag = ManualTallerRAG(_RetrieverFalso(docs), llm)  # type: ignore[arg-type]

    assert rag.search("perno") == docs
    assert llm.recibido is None
