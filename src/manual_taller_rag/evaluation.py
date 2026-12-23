"""Evaluación del retrieval sobre el set de consultas del manual (RF-11, F5).

Mide, para las consultas con respuesta conocida, ``hit@k`` (al menos una página
esperada aparece en el top-k) y ``recall@k`` (fracción de páginas esperadas
recuperadas). Las consultas fuera de alcance no cuentan en las métricas: se
listan aparte para revisarlas a mano (el umbral de "no lo sé" es D-03).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from langchain_core.documents import Document


class RetrieverPort(Protocol):
    """Puerto mínimo del retriever para poder evaluar sin Chroma ni LLM."""

    def retrieve(self, query: str) -> list[Document]: ...


@dataclass(frozen=True)
class CasoEvaluacion:
    """Una consulta del set con las páginas del manual donde está la respuesta."""

    id: str
    categoria: str
    pregunta: str
    paginas_esperadas: tuple[int, ...]
    notas: str = ""

    @property
    def fuera_de_alcance(self) -> bool:
        return not self.paginas_esperadas


@dataclass(frozen=True)
class ResultadoCaso:
    """Resultado de evaluar un caso concreto."""

    caso: CasoEvaluacion
    paginas_recuperadas: tuple[int, ...]

    @property
    def acierto(self) -> bool:
        return bool(set(self.caso.paginas_esperadas) & set(self.paginas_recuperadas))

    @property
    def recall(self) -> float:
        esperadas = set(self.caso.paginas_esperadas)
        if not esperadas:
            return 0.0
        return len(esperadas & set(self.paginas_recuperadas)) / len(esperadas)


@dataclass(frozen=True)
class MetricasEvaluacion:
    """Resumen agregado de la evaluación."""

    k: int
    resultados: tuple[ResultadoCaso, ...]

    @property
    def evaluables(self) -> list[ResultadoCaso]:
        return [r for r in self.resultados if not r.caso.fuera_de_alcance]

    @property
    def fuera_de_alcance(self) -> list[ResultadoCaso]:
        return [r for r in self.resultados if r.caso.fuera_de_alcance]

    @property
    def aciertos(self) -> int:
        return sum(1 for r in self.evaluables if r.acierto)

    @property
    def hit_at_k(self) -> float:
        total = len(self.evaluables)
        return self.aciertos / total if total else 0.0

    @property
    def recall_at_k(self) -> float:
        total = len(self.evaluables)
        return sum(r.recall for r in self.evaluables) / total if total else 0.0

    @property
    def fallos(self) -> list[ResultadoCaso]:
        return [r for r in self.evaluables if not r.acierto]


def cargar_casos(path: Path) -> list[CasoEvaluacion]:
    """Carga y valida ``queries.json`` (formato ``{"casos": [...]}``)."""
    datos = json.loads(Path(path).read_text(encoding="utf-8"))
    crudos: Any = datos.get("casos") if isinstance(datos, dict) else datos
    if not isinstance(crudos, list) or not crudos:
        raise ValueError(f"{path}: el set de evaluación no contiene casos")
    casos: list[CasoEvaluacion] = []
    vistos: set[str] = set()
    for i, crudo in enumerate(crudos, start=1):
        if not isinstance(crudo, dict):
            raise ValueError(f"{path}: el caso #{i} no es un objeto")
        caso_id = str(crudo.get("id", "")).strip()
        pregunta = str(crudo.get("pregunta", "")).strip()
        if not caso_id or not pregunta:
            raise ValueError(f"{path}: caso #{i} sin id o pregunta")
        if caso_id in vistos:
            raise ValueError(f"{path}: id duplicado {caso_id!r}")
        vistos.add(caso_id)
        paginas = crudo.get("paginas_esperadas", [])
        if not isinstance(paginas, list) or any(
            not isinstance(p, int) or isinstance(p, bool) or p <= 0 for p in paginas
        ):
            raise ValueError(f"{path}: paginas_esperadas inválidas en {caso_id}")
        casos.append(
            CasoEvaluacion(
                id=caso_id,
                categoria=str(crudo.get("categoria", "")),
                pregunta=pregunta,
                paginas_esperadas=tuple(paginas),
                notas=str(crudo.get("notas", "")),
            )
        )
    return casos


def _paginas(chunks: list[Document]) -> tuple[int, ...]:
    """Páginas únicas recuperadas, conservando el orden de relevancia."""
    vistas: list[int] = []
    for chunk in chunks:
        pagina = chunk.metadata.get("page")
        try:
            numero = int(pagina)
        except (TypeError, ValueError):
            continue
        if numero not in vistas:
            vistas.append(numero)
    return tuple(vistas)


def evaluar_retrieval(
    retriever: RetrieverPort, casos: list[CasoEvaluacion], *, k: int
) -> MetricasEvaluacion:
    """Ejecuta el retriever sobre cada caso y calcula hit@k / recall@k."""
    resultados: list[ResultadoCaso] = []
    for caso in casos:
        chunks = retriever.retrieve(caso.pregunta)
        resultados.append(
            ResultadoCaso(caso=caso, paginas_recuperadas=_paginas(chunks[:k]))
        )
    return MetricasEvaluacion(k=k, resultados=tuple(resultados))


def metricas_a_dict(metricas: MetricasEvaluacion) -> dict[str, Any]:
    """Serializa las métricas para ``--json`` (estable y legible por máquinas)."""
    return {
        "k": metricas.k,
        "total_casos": len(metricas.resultados),
        "evaluables": len(metricas.evaluables),
        "aciertos": metricas.aciertos,
        "hit_at_k": round(metricas.hit_at_k, 4),
        "recall_at_k": round(metricas.recall_at_k, 4),
        "fuera_de_alcance": len(metricas.fuera_de_alcance),
        "casos": [
            {
                "id": r.caso.id,
                "categoria": r.caso.categoria,
                "pregunta": r.caso.pregunta,
                "paginas_esperadas": list(r.caso.paginas_esperadas),
                "paginas_recuperadas": list(r.paginas_recuperadas),
                "hit": r.acierto if not r.caso.fuera_de_alcance else None,
                "recall": round(r.recall, 4) if not r.caso.fuera_de_alcance else None,
            }
            for r in metricas.resultados
        ],
    }
