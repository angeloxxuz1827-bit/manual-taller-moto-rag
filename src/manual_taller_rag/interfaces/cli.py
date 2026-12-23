"""CLI de pruebas del RAG sin Telegram (RF-08).

Uso:
    python -m manual_taller_rag.interfaces.cli "¿qué par de apriete lleva el perno de la cubierta?"
    python -m manual_taller_rag.interfaces.cli          # REPL interactivo

El índice se lee de ``CHROMA_PERSIST_DIR``; el LLM y los parámetros MMR,
de ``.env``.
"""

from __future__ import annotations

import sys

from langchain_core.documents import Document

from manual_taller_rag.config import build_rag
from manual_taller_rag.rag import ManualTallerRAG


def _formatar_fuentes(chunks: list[Document]) -> str:
    """Resumen de páginas citadas: 'p.130 (tabla), p.116 (texto)'."""
    fuentes = []
    for chunk in chunks:
        meta = chunk.metadata
        tipo = "tabla" if meta.get("kind") == "table" else "texto"
        fuentes.append(f"p.{meta.get('page', '?')} ({tipo})")
    return ", ".join(fuentes)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    rag = build_rag()

    if argv:
        respuesta = rag.answer(" ".join(argv), usuario_id="cli")
        print(respuesta.answer)
        print(f"\nFuentes: {_formatar_fuentes(respuesta.chunks)}")
        return 0

    print(
        "RAG del manual de taller — escribe tu pregunta "
        "('salir' para terminar, 'limpiar' para olvidar la conversación)"
    )
    while True:
        try:
            pregunta = input("\npregunta> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not pregunta or pregunta.lower() in {"salir", "exit", "quit"}:
            break
        if pregunta.lower() in {"limpiar", "/limpiar"}:
            rag.limpiar_historial("cli")
            print("Historial de conversación borrado.")
            continue
        respuesta = rag.answer(pregunta, usuario_id="cli")
        print(respuesta.answer)
        print(f"Fuentes: {_formatar_fuentes(respuesta.chunks)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
