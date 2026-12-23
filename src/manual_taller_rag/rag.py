"""Orquestación RAG: pregunta → retrieval MMR → respuesta en español con citas (RF-06).

El núcleo no conoce interfaces (Telegram/CLI) ni proveedores: recibe un
retriever y un LLM ya construidos (ver ``config.build_rag``), y opcionalmente un
historial de conversación en memoria para recordar los últimos N turnos por
usuario (RF-07).
"""

from __future__ import annotations

from dataclasses import dataclass

from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel

from manual_taller_rag.chat_history import (
    HistorialConversacion,
    consulta_recuperacion,
    formatear_historial,
)
from manual_taller_rag.generation.prompts import PLANTILLA_RESPUESTA, construir_contexto
from manual_taller_rag.retrieval.retriever import MMRRetriever


@dataclass(frozen=True)
class RespuestaRAG:
    """Resultado de una consulta: respuesta + chunks que la respaldan."""

    answer: str
    chunks: list[Document]


class ManualTallerRAG:
    """Cadena orquestadora del manual de taller."""

    def __init__(
        self,
        retriever: MMRRetriever,
        llm: BaseChatModel,
        history: HistorialConversacion | None = None,
    ) -> None:
        self._retriever = retriever
        self._llm = llm
        self._history = history

    def search(self, pregunta: str) -> list[Document]:
        """Solo retrieval: chunks relevantes sin pasar por el LLM."""
        return self._retriever.retrieve(pregunta)

    def limpiar_historial(self, usuario_id: str | int) -> None:
        """Olvida la conversación previa de un usuario (si hay memoria)."""
        if self._history is not None:
            self._history.limpiar(usuario_id)

    def _turnos_previos(self, usuario_id: str | int | None) -> list:
        if self._history is None or usuario_id is None:
            return []
        return self._history.turnos(usuario_id)

    def answer(
        self, pregunta: str, usuario_id: str | int | None = None
    ) -> RespuestaRAG:
        """Responde la pregunta citando las páginas del manual usadas.

        Con ``usuario_id`` y memoria configurada, rescata los últimos turnos de
        ese usuario, expande la consulta de retrieval si la pregunta es un
        seguimiento («¿y el par 2?») y guarda el nuevo turno.
        """
        turnos = self._turnos_previos(usuario_id)
        consulta = consulta_recuperacion(pregunta, turnos)
        chunks = self._retriever.retrieve(consulta)
        if not chunks:
            texto = "No encontré fragmentos del manual para esa pregunta."
            if self._history is not None and usuario_id is not None:
                self._history.agregar_turno(usuario_id, pregunta, texto)
            return RespuestaRAG(answer=texto, chunks=[])
        prompt = PLANTILLA_RESPUESTA.invoke(
            {
                "contexto": construir_contexto(chunks),
                "pregunta": pregunta,
                "historial": formatear_historial(turnos) or "Sin turnos previos.",
            }
        )
        respuesta = self._llm.invoke(prompt)
        texto = getattr(respuesta, "text", None)
        if not isinstance(texto, str):
            texto = respuesta.content if isinstance(respuesta.content, str) else str(respuesta.content)
        if self._history is not None and usuario_id is not None:
            self._history.agregar_turno(usuario_id, pregunta, texto)
        return RespuestaRAG(answer=texto, chunks=chunks)
