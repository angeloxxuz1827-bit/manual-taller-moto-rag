"""Prompts del RAG en español: contexto con páginas + instrucción de citar (RF-06)."""

from __future__ import annotations

from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate

PLANTILLA_RESPUESTA = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Eres un mecánico experto en motocicletas Suzuki. Respondes SIEMPRE en español, "
            "de forma breve y práctica, usando EXCLUSIVAMENTE el contexto del manual de taller "
            "entregado. Cita la página usada en el formato (p. 130) justo tras la frase o dato "
            "que la respalda. Si el contexto no contiene la respuesta, dilo claramente con la "
            "frase exacta \"No encuentro esa información en el manual\" y no inventes datos.",
        ),
        (
            "human",
            "Contexto del manual (fragmentos con su página):\n\n{contexto}\n\n"
            "Pregunta: {pregunta}",
        ),
    ]
)


def construir_contexto(chunks: list[Document]) -> str:
    """Serializa los chunks recuperados con su página como fuente visible."""
    partes: list[str] = []
    for i, chunk in enumerate(chunks, start=1):
        meta = chunk.metadata
        tipo = "tabla" if meta.get("kind") == "table" else "texto"
        partes.append(
            f"[Fragmento {i} — página {meta.get('page', '?')} ({tipo})]\n{chunk.page_content}"
        )
    return "\n\n".join(partes)
