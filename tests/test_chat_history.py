"""Tests de la memoria de conversación por usuario (F6, RF-07)."""

from __future__ import annotations

import pytest

from manual_taller_rag.chat_history import (
    HistorialConversacion,
    Turno,
    consulta_recuperacion,
    es_seguimiento,
    formatear_historial,
)


def test_guardar_y_recuperar_turnos_por_usuario() -> None:
    historial = HistorialConversacion(max_turns=6)
    historial.agregar_turno("u1", "¿Par del sensor HO2?", "25 N·m (p. 130).")
    historial.agregar_turno(222, "hola", "respuesta")

    assert historial.turnos("u1") == [
        Turno("¿Par del sensor HO2?", "25 N·m (p. 130).")
    ]
    assert historial.turnos("222") == [Turno("hola", "respuesta")]
    assert historial.turnos("otro") == []


def test_respeta_limite_de_turnos_y_ordena_del_mas_viejo_al_ultimo() -> None:
    historial = HistorialConversacion(max_turns=2)
    for i in range(1, 5):
        historial.agregar_turno("u1", f"p{i}", f"r{i}")

    assert [t.pregunta for t in historial.turnos("u1")] == ["p3", "p4"]


def test_max_turns_cero_no_guarda_nada() -> None:
    historial = HistorialConversacion(max_turns=0)
    historial.agregar_turno("u1", "p", "r")
    assert historial.turnos("u1") == []


def test_max_turns_negativo_es_invalido() -> None:
    with pytest.raises(ValueError):
        HistorialConversacion(max_turns=-1)


def test_turnos_devuelve_copia_y_limpiar_funciona() -> None:
    historial = HistorialConversacion(max_turns=3)
    historial.agregar_turno("u1", "p", "r")
    copia = historial.turnos("u1")
    copia.append(Turno("falsa", "falsa"))
    assert len(historial.turnos("u1")) == 1

    historial.limpiar("u1")
    assert historial.turnos("u1") == []

    historial.agregar_turno("u1", "p", "r")
    historial.agregar_turno("u2", "p", "r")
    historial.limpiar_todo()
    assert historial.turnos("u1") == []
    assert historial.turnos("u2") == []


@pytest.mark.parametrize(
    "pregunta",
    ["¿y el par 2?", "y la trasera", "¿y eso cuánto vale?", "también la delantera", "¿y?"],
)
def test_detecta_preguntas_de_seguimiento(pregunta: str) -> None:
    assert es_seguimiento(pregunta) is True


@pytest.mark.parametrize(
    "pregunta",
    [
        "¿Qué par de apriete lleva el sensor HO2?",
        "¿Cuál es la holgura estándar de la cadena de transmisión?",
        "Explícame cómo se ajusta el embrague",
        "",
    ],
)
def test_preguntas_autocontenidas_no_son_seguimiento(pregunta: str) -> None:
    assert es_seguimiento(pregunta) is False


def test_consulta_recuperacion_expande_solo_seguimientos() -> None:
    turnos = [Turno("¿Qué par de apriete lleva el sensor HO2?", "25 N·m (p. 130).")]

    assert consulta_recuperacion("¿y el par 2?", turnos) == (
        "¿Qué par de apriete lleva el sensor HO2? ¿y el par 2?"
    )
    assert (
        consulta_recuperacion("¿Cuál es la presión de los neumáticos?", turnos)
        == "¿Cuál es la presión de los neumáticos?"
    )
    assert consulta_recuperacion("¿y el par 2?", []) == "¿y el par 2?"


def test_no_duplica_consulta_si_el_turno_previo_es_igual() -> None:
    turnos = [Turno("¿y el par 2?", "respuesta")]
    assert consulta_recuperacion("¿y el par 2?", turnos) == "¿y el par 2?"


def test_formatear_historial_incluye_turnos_y_recorta_respuestas_largas() -> None:
    assert formatear_historial([]) == ""
    texto = formatear_historial(
        [
            Turno("pregunta 1", "x" * 700),
            Turno("pregunta 2", "respuesta corta"),
        ],
        max_chars_respuesta=100,
    )
    bloques = texto.split("\n\n")
    assert len(bloques) == 2
    assert bloques[0].startswith("Usuario: pregunta 1\nAsistente: ")
    assert bloques[0].endswith("…")
    assert len(bloques[0]) < 200
    assert bloques[1] == "Usuario: pregunta 2\nAsistente: respuesta corta"
