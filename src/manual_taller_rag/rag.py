"""Orquestación RAG: pregunta → retrieval MMR → respuesta en español con citas (RF-06).

El núcleo no conoce interfaces (Telegram/CLI) ni proveedores: recibe un
retriever y un LLM ya construidos (ver ``config.build_rag``).
"""

from __future__ import annotations

from dataclasses import dataclass

from langchain_core.documents import Document
from langchain_core.language_models.chat_models import BaseChatModel

from manual_taller_rag.generation.prompts import PLANTILLA_RESPUESTA, construir_contexto
from manual_taller_rag.retrieval.retriever import MMRRetriever


@dataclass(frozen=True)
class RespuestaRAG:
    """Resultado de una consulta: respuesta + chunks que la respaldan."""

    answer: str
    chunks: list[Document]


class ManualTallerRAG:
    """Cadena orquestadora del manual de taller."""

    def __init__(self, retriever: MMRRetriever, llm: BaseChatModel) -> None:
        self._retriever = retriever
        self._llm = llm

    def search(self, pregunta: str) -> list[Document]:
        """Solo retrieval: chunks relevantes sin pasar por el LLM."""
        return self._retriever.retrieve(pregunta)

    def answer(self, pregunta: str) -> RespuestaRAG:
        """Responde la pregunta citando las páginas del manual usadas."""
        chunks = self._retriever.retrieve(pregunta)
        if not chunks:
            return RespuestaRAG(
                answer="No encontré fragmentos del manual para esa pregunta.", chunks=[]
            )
        prompt = PLANTILLA_RESPUESTA.invoke(
            {"contexto": construir_contexto(chunks), "pregunta": pregunta}
        )
        respuesta = self._llm.invoke(prompt)
        texto = getattr(respuesta, "text", None)
        if not isinstance(texto, str):
            texto = respuesta.content if isinstance(respuesta.content, str) else str(respuesta.content)
        return RespuestaRAG(answer=texto, chunks=chunks)
