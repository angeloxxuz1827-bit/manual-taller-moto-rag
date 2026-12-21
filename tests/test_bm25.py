"""Tests del índice BM25 y del tokenizador léxico."""

from __future__ import annotations

from manual_taller_rag.retrieval.bm25 import BM25Index, normalizar_texto, tokenizar


def test_normalizar_quita_acentos_y_minusculas() -> None:
    assert normalizar_texto("¿Qué Presión lleva?") == "¿que presion lleva?"


def test_tokenizar_quita_stopwords_y_conserva_codigos() -> None:
    tokens = tokenizar("¿Qué significa el DTC C13 y qué comprueba el manual?")
    assert "c13" in tokens
    assert "dtc" in tokens
    assert "que" not in tokens
    assert "el" not in tokens


def test_bm25_prioriza_el_codigo_exacto() -> None:
    index = BM25Index(
        ids=["frenos", "c13", "bujia"],
        documentos=[
            "El sistema de frenos antibloqueo revisa la presión.",
            "DTC P0105 / P0107 (C13): comprobación del circuito de alimentación del sensor IAP.",
            "La bujía NGK se sustituye cada 6000 km.",
        ],
    )
    resultados = index.search("¿Qué significa el DTC C13?", k=3)
    assert resultados
    assert resultados[0][0] == "c13"


def test_bm25_coincide_con_acentos() -> None:
    index = BM25Index(
        ids=["aceite", "bujia"],
        documentos=["El filtro de aceite se cambia cada 5000 km.", "Bujía NGK MR8E-9"],
    )
    assert index.search("bujia", k=1)[0][0] == "bujia"
    assert index.search("presión", k=1) == []


def test_bm25_consulta_vacia_o_solo_stopwords() -> None:
    index = BM25Index(ids=["a"], documentos=["El filtro de aceite"])
    assert index.search("", k=5) == []
    assert index.search("de la el que", k=5) == []
