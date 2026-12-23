"""Tests de generación (prompt/contexto) y de la cadena RAG con dobles."""

from __future__ import annotations

from typing import Any

from langchain_core.documents import Document

from manual_taller_rag.chat_history import HistorialConversacion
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


class _RetrieverGrabador:
    """Registra las consultas de retrieval y devuelve chunks fijos."""

    def __init__(self, docs: list[Document]) -> None:
        self._docs = docs
        self.consultas: list[str] = []

    def retrieve(self, query: str) -> list[Document]:
        self.consultas.append(query)
        return self._docs


class _LLMGrabador:
    """Registra todos los prompts recibidos."""

    def __init__(self) -> None:
        self.recibidos: list[Any] = []

    def invoke(self, prompt: Any) -> Any:
        self.recibidos.append(prompt)

        class _Respuesta:
            content = "Respuesta (p. 130)."

        return _Respuesta()


def test_rag_memoria_expande_seguimiento_y_envia_historial() -> None:
    retriever = _RetrieverGrabador([_chunk_prueba()])
    llm = _LLMGrabador()
    historial = HistorialConversacion(max_turns=2)
    rag = ManualTallerRAG(retriever, llm, history=historial)  # type: ignore[arg-type]

    rag.answer("¿Qué par de apriete lleva el sensor HO2?", usuario_id="u1")
    rag.answer("¿y el par 2?", usuario_id="u1")

    assert retriever.consultas[0] == "¿Qué par de apriete lleva el sensor HO2?"
    assert "sensor HO2" in retriever.consultas[1]
    assert "¿y el par 2?" in retriever.consultas[1]
    prompt2 = llm.recibidos[-1].to_messages()[-1].content
    assert "Usuario: ¿Qué par de apriete lleva el sensor HO2?" in prompt2
    assert "Asistente: Respuesta (p. 130)." in prompt2
    assert "Pregunta: ¿y el par 2?" in prompt2

    turnos = historial.turnos("u1")
    assert [t.pregunta for t in turnos] == [
        "¿Qué par de apriete lleva el sensor HO2?",
        "¿y el par 2?",
    ]

    # máximo 2 turnos: entra uno nuevo y sale el más viejo
    rag.answer("¿Cuál es la presión de los neumáticos?", usuario_id="u1")
    assert [t.pregunta for t in historial.turnos("u1")] == [
        "¿y el par 2?",
        "¿Cuál es la presión de los neumáticos?",
    ]
    # pregunta autocontenida: no se expande la consulta de retrieval
    assert retriever.consultas[-1] == "¿Cuál es la presión de los neumáticos?"


def test_rag_memoria_aislada_por_usuario_y_se_puede_limpiar() -> None:
    retriever = _RetrieverGrabador([_chunk_prueba()])
    llm = _LLMGrabador()
    historial = HistorialConversacion(max_turns=6)
    rag = ManualTallerRAG(retriever, llm, history=historial)  # type: ignore[arg-type]

    rag.answer("¿Qué par lleva el sensor HO2?", usuario_id="u1")
    rag.answer("¿y el par 2?", usuario_id="u2")

    assert retriever.consultas[-1] == "¿y el par 2?"
    prompt2 = llm.recibidos[-1].to_messages()[-1].content
    assert "Sin turnos previos." in prompt2
    assert historial.turnos("u2")[0].pregunta == "¿y el par 2?"

    rag.limpiar_historial("u1")
    assert historial.turnos("u1") == []
    assert len(historial.turnos("u2")) == 1


def test_rag_sin_usuario_no_usa_ni_guarda_memoria() -> None:
    retriever = _RetrieverGrabador([_chunk_prueba()])
    llm = _LLMGrabador()
    historial = HistorialConversacion(max_turns=6)
    rag = ManualTallerRAG(retriever, llm, history=historial)  # type: ignore[arg-type]

    rag.answer("¿y el par 2?")

    assert retriever.consultas == ["¿y el par 2?"]
    assert historial.turnos("None") == []
    assert historial.turnos("cli") == []


def test_rag_sin_chunks_guarda_turno_con_mensaje_de_no_encontrado() -> None:
    retriever = _RetrieverGrabador([])
    llm = _LLMGrabador()
    historial = HistorialConversacion(max_turns=6)
    rag = ManualTallerRAG(retriever, llm, history=historial)  # type: ignore[arg-type]

    respuesta = rag.answer("¿y el par 2?", usuario_id="u1")

    assert "No encontré" in respuesta.answer
    assert llm.recibidos == []
    assert historial.turnos("u1")[0].pregunta == "¿y el par 2?"
