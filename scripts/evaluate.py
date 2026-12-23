"""Evaluación de retrieval sobre ``tests/evals/queries.json`` (F5).

Uso:
    python scripts/evaluate.py                 # k de RETRIEVAL_K (.env)
    python scripts/evaluate.py --k 6
    python scripts/evaluate.py --json
    python scripts/evaluate.py --min-hit 0.85  # sale con código 1 si no llega

Métricas: hit@k (al menos una página esperada en el top-k) y recall@k
(fracción de páginas esperadas recuperadas). Las consultas fuera de alcance se
listan aparte y no cuentan en las métricas.

Se ejecuta en local contra el índice de ``CHROMA_PERSIST_DIR`` (ver
``docs/dev-local.md``); no necesita LLM.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable

from manual_taller_rag.config import PROJECT_ROOT, build_retriever, load_settings
from manual_taller_rag.evaluation import (
    MetricasEvaluacion,
    cargar_casos,
    evaluar_retrieval,
    metricas_a_dict,
)
from manual_taller_rag.evaluation import RetrieverPort

DEFAULT_QUERIES = PROJECT_ROOT / "tests" / "evals" / "queries.json"


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Evalúa el retrieval del manual (hit@k / recall@k)."
    )
    parser.add_argument(
        "--queries",
        type=Path,
        default=DEFAULT_QUERIES,
        help=f"Ruta del set JSON (default: {DEFAULT_QUERIES})",
    )
    parser.add_argument("--k", type=int, default=None, help="Top-k (default: RETRIEVAL_K)")
    parser.add_argument("--fetch-k", type=int, default=None, help="fetch_k de MMR")
    parser.add_argument("--lambda-mult", type=float, default=None, help="lambda de MMR")
    parser.add_argument("--json", action="store_true", help="Salida JSON")
    parser.add_argument(
        "--min-hit",
        type=float,
        default=None,
        help="Umbral mínimo de hit@k (si no se alcanza, código de salida 1)",
    )
    return parser


def _imprimir_texto(metricas: MetricasEvaluacion) -> None:
    print(f"Evaluación de retrieval (k={metricas.k})")
    print("-" * 72)
    for r in metricas.resultados:
        esperadas = r.caso.paginas_esperadas
        rec = list(r.paginas_recuperadas)
        if r.caso.fuera_de_alcance:
            estado = "fuera de alcance"
        else:
            estado = "OK" if r.acierto else "FALLO"
        print(
            f"[{r.caso.id}] {estado:>16} | esperadas={list(esperadas)} "
            f"recuperadas={rec} | {r.caso.pregunta}"
        )
    print("-" * 72)
    print(
        f"Evaluables: {len(metricas.evaluables)} | Aciertos: {metricas.aciertos} | "
        f"hit@{metricas.k}: {metricas.hit_at_k:.1%} | "
        f"recall@{metricas.k}: {metricas.recall_at_k:.1%}"
    )
    if metricas.fallos:
        print("\nFallos:")
        for r in metricas.fallos:
            print(
                f"  - {r.caso.id}: esperadas {list(r.caso.paginas_esperadas)}, "
                f"recuperadas {list(r.paginas_recuperadas)} — {r.caso.pregunta}"
            )
    fuera = metricas.fuera_de_alcance
    if fuera:
        print("\nFuera de alcance (informativo, no cuentan en hit/recall):")
        for r in fuera:
            print(
                f"  - {r.caso.id}: recuperadas {list(r.paginas_recuperadas)} — "
                f"{r.caso.pregunta}"
            )


def main(
    argv: list[str] | None = None,
    *,
    retriever_factory: Callable[..., RetrieverPort] = build_retriever,
) -> int:
    args = construir_parser().parse_args(argv)
    if args.k is not None and args.k <= 0:
        print("--k debe ser mayor que 0", file=sys.stderr)
        return 2
    try:
        casos = cargar_casos(args.queries)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        return 1

    settings = load_settings()
    k = args.k if args.k is not None else settings.retrieval_k
    retriever = retriever_factory(
        settings,
        k=args.k,
        fetch_k=args.fetch_k,
        lambda_mult=args.lambda_mult,
    )
    metricas = evaluar_retrieval(retriever, casos, k=k)

    if args.json:
        print(json.dumps(metricas_a_dict(metricas), ensure_ascii=False, indent=2))
    else:
        _imprimir_texto(metricas)

    if args.min_hit is not None and metricas.hit_at_k < args.min_hit:
        print(
            f"hit@{k} ({metricas.hit_at_k:.1%}) por debajo del umbral "
            f"{args.min_hit:.1%}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
