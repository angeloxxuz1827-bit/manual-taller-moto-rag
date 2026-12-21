"""Ingesta del manual: storage → extract → chunk → embed → index (RF-04).

Uso:
    python scripts/ingest.py --file data/manual/GSX_GIXXER250.pdf
    python scripts/ingest.py                    # primer PDF de data/manual/
    python scripts/ingest.py --sin-s3           # no subir el PDF al bucket

Idempotente (RNF-03): re-ejecutar no duplica chunks (upsert por ID estable).
Con el manual completo, la extracción tarda ~5 min y los embeddings de
~2000 chunks unos minutos más.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from manual_taller_rag.config import PROJECT_ROOT, load_settings
from manual_taller_rag.ingestion.pipeline import run_ingest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ingiere el PDF del manual en el vector store (idempotente)."
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=None,
        help="Ruta del PDF (default: primer PDF de data/manual/)",
    )
    parser.add_argument(
        "--sin-s3",
        action="store_true",
        help="No subir el PDF al bucket aunque el driver sea s3",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    pdf = args.file
    if pdf is None:
        candidatos = sorted((PROJECT_ROOT / "data" / "manual").glob("*.pdf"))
        if not candidatos:
            print(f"No hay PDFs en {PROJECT_ROOT / 'data' / 'manual'}; usa --file <ruta>", file=sys.stderr)
            return 1
        pdf = candidatos[0]
    pdf = pdf if pdf.is_absolute() else (PROJECT_ROOT / pdf)

    settings = load_settings()
    try:
        resultado = run_ingest(pdf, settings, upload_remote=not args.sin_s3)
    except FileNotFoundError as error:
        print(str(error), file=sys.stderr)
        return 1

    print(
        f"\nIngesta completa: bloques={resultado.bloques} chunks={resultado.chunks} "
        f"indexados={resultado.total_indexados} "
        f"subido_remoto={'si' if resultado.subido_remoto else 'no'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
