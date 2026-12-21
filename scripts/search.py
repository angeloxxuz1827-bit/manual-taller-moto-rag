"""Búsqueda en el índice sin invocar al LLM (solo retrieval MMR).

Uso:
    python scripts/search.py "par de apriete de la tapa"

Muestra los chunks recuperados con su página y tipo; útil para depurar el
retrieval o para consultas sin coste de chat.
"""

from __future__ import annotations

import sys

from manual_taller_rag.config import build_rag
from manual_taller_rag.interfaces.cli import _formatar_fuentes


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    pregunta = " ".join(argv).strip()
    if not pregunta:
        print('Uso: python scripts/search.py "pregunta"', file=sys.stderr)
        return 2

    rag = build_rag()
    chunks = rag.search(pregunta)
    for i, chunk in enumerate(chunks, start=1):
        meta = chunk.metadata
        print(f"[{i}] p.{meta.get('page', '?')} ({meta.get('kind', '?')})")
        print(chunk.page_content)
        print()
    print(f"Fuentes: {_formatar_fuentes(chunks)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
