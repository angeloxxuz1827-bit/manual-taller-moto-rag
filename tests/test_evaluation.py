"""Tests del set de evaluación y de las métricas de retrieval (F5)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from langchain_core.documents import Document

from manual_taller_rag.config import PROJECT_ROOT
from manual_taller_rag.evaluation import (
    CasoEvaluacion,
    cargar_casos,
    evaluar_retrieval,
    metricas_a_dict,
)

QUERIES_JSON = PROJECT_ROOT / "tests" / "evals" / "queries.json"


def _doc(pagina: int) -> Document:
    return Document(page_content=f"texto p.{pagina}", metadata={"page": pagina, "kind": "text"})


class _RetrieverFijo:
    def __init__(self, por_pregunta: dict[str, list[Document]]) -> None:
        self._por_pregunta = por_pregunta

    def retrieve(self, query: str) -> list[Document]:
        return self._por_pregunta.get(query, [])


def _cargar_script_evaluate() -> ModuleType:
    ruta = PROJECT_ROOT / "scripts" / "evaluate.py"
    spec = importlib.util.spec_from_file_location("evaluate_script", ruta)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_set_real_es_valido_y_tiene_casos_con_y_sin_respuesta() -> None:
    casos = cargar_casos(QUERIES_JSON)
    ids = [c.id for c in casos]

    assert len(casos) >= 15
    assert len(ids) == len(set(ids))
    assert any(not c.fuera_de_alcance for c in casos)
    assert any(c.fuera_de_alcance for c in casos)
    assert all(
        isinstance(p, int) and p > 0
        for c in casos
        for p in c.paginas_esperadas
    )


def test_cargar_casos_rechaza_ids_duplicados(tmp_path: Path) -> None:
    ruta = tmp_path / "queries.json"
    ruta.write_text(
        json.dumps(
            {
                "casos": [
                    {"id": "a", "pregunta": "uno", "paginas_esperadas": [1]},
                    {"id": "a", "pregunta": "dos", "paginas_esperadas": [2]},
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicado"):
        cargar_casos(ruta)


def test_cargar_casos_rechaza_paginas_invalidas(tmp_path: Path) -> None:
    ruta = tmp_path / "queries.json"
    ruta.write_text(
        json.dumps({"casos": [{"id": "a", "pregunta": "uno", "paginas_esperadas": [0]}]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="paginas_esperadas"):
        cargar_casos(ruta)


def test_evaluar_retrieval_calcula_hit_y_recall() -> None:
    casos = [
        CasoEvaluacion("c1", "torque", "pregunta 1", (130, 126)),
        CasoEvaluacion("c2", "torque", "pregunta 2", (50,)),
        CasoEvaluacion("c3", "fuera", "pregunta 3", ()),
    ]
    retriever = _RetrieverFijo(
        {
            "pregunta 1": [_doc(130), _doc(10), _doc(126)],
            "pregunta 2": [_doc(130)],
            "pregunta 3": [_doc(1)],
        }
    )

    metricas = evaluar_retrieval(retriever, casos, k=3)

    assert len(metricas.evaluables) == 2
    assert len(metricas.fuera_de_alcance) == 1
    assert metricas.aciertos == 1
    assert metricas.hit_at_k == 0.5
    # c1 recupera sus 2 páginas esperadas (130 y 126) → recall 1; c2 → 0
    assert metricas.recall_at_k == pytest.approx(0.5)
    assert [r.caso.id for r in metricas.fallos] == ["c2"]


def test_evaluar_retrieval_respeta_top_k() -> None:
    casos = [CasoEvaluacion("c1", "torque", "pregunta", (130,))]
    retriever = _RetrieverFijo({"pregunta": [_doc(10), _doc(20), _doc(130)]})

    metricas = evaluar_retrieval(retriever, casos, k=2)

    assert metricas.resultados[0].paginas_recuperadas == (10, 20)
    assert metricas.hit_at_k == 0.0


def test_metricas_a_dict_es_serializable() -> None:
    casos = [
        CasoEvaluacion("c1", "torque", "pregunta", (130,)),
        CasoEvaluacion("c2", "fuera", "otra", ()),
    ]
    retriever = _RetrieverFijo({"pregunta": [_doc(130)], "otra": [_doc(2)]})

    data = metricas_a_dict(evaluar_retrieval(retriever, casos, k=1))

    assert data["k"] == 1
    assert data["evaluables"] == 1
    assert data["aciertos"] == 1
    assert data["hit_at_k"] == 1.0
    assert data["recall_at_k"] == 1.0
    assert data["casos"][0]["hit"] is True
    assert data["casos"][1]["hit"] is None
    json.dumps(data)


def test_script_evaluate_imprime_json_con_factory_falsa(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = tmp_path / "queries.json"
    ruta.write_text(
        json.dumps(
            {
                "casos": [
                    {
                        "id": "c1",
                        "categoria": "torque",
                        "pregunta": "pregunta 1",
                        "paginas_esperadas": [130],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    def fabrica(settings: Any, **kwargs: Any) -> _RetrieverFijo:
        assert kwargs["k"] == 1
        return _RetrieverFijo({"pregunta 1": [_doc(130)]})

    modulo = _cargar_script_evaluate()
    codigo = modulo.main(
        ["--queries", str(ruta), "--k", "1", "--json", "--min-hit", "1.0"],
        retriever_factory=fabrica,
    )

    assert codigo == 0
    salida = json.loads(capsys.readouterr().out)
    assert salida["hit_at_k"] == 1.0
    assert salida["casos"][0]["paginas_recuperadas"] == [130]


def test_script_evaluate_falla_si_no_alcanza_min_hit(tmp_path: Path) -> None:
    ruta = tmp_path / "queries.json"
    ruta.write_text(
        json.dumps(
            {"casos": [{"id": "c1", "pregunta": "p", "paginas_esperadas": [130]}]}
        ),
        encoding="utf-8",
    )

    def fabrica(settings: Any, **kwargs: Any) -> _RetrieverFijo:
        return _RetrieverFijo({"p": [_doc(10)]})

    modulo = _cargar_script_evaluate()
    # main no lanza SystemExit: devuelve 1 si no alcanza el umbral
    assert modulo.main(["--queries", str(ruta), "--min-hit", "0.9"], retriever_factory=fabrica) == 1
