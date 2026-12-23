"""Historial de conversación en memoria: últimos N turnos por usuario (RF-07).

- Un **turno** = pregunta del usuario + respuesta del asistente.
- Cada usuario (chat de Telegram, sesión de CLI) tiene su propio historial.
- Solo se guardan los últimos ``max_turns`` turnos; el resto se descarta.
- La memoria es **en memoria del proceso** (se pierde al reiniciar); en EC2
  multi-proceso habría que persistirla (ver Fase 9 en ``docs/SPECS.md``).
"""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Turno:
    """Una interacción pregunta → respuesta."""

    pregunta: str
    respuesta: str


#: Palabras/expresiones que sugieren que la pregunta depende del turno anterior.
_CONECTORES_SEGUIMIENTO = (
    "y ",
    "y,",
    "y?",
    "y ¿",
    "y que",
    "y qué",
    "y cual",
    "y cuál",
    "y cuanto",
    "y cuánto",
    "y como",
    "y cómo",
    "y donde",
    "y dónde",
    "y el",
    "y la",
    "y los",
    "y las",
    "también",
    "tambien",
    "entonces",
    "ese ",
    "esa ",
    "eso ",
    "esto ",
    "el otro",
    "la otra",
    "lo mismo",
    "ahora ",
    "y para",
    "y si",
)


def es_seguimiento(pregunta: str) -> bool:
    """Heurística: ¿la pregunta parece referirse al turno anterior?

    Ejemplos que dan True: «¿y el par 2?», «y la trasera», «¿y eso cuánto vale?».
    Las preguntas autocontenidas («¿Qué par lleva el sensor HO2?») dan False y
    se recuperan sin arrastrar el tema anterior.
    """
    normalizada = " ".join(pregunta.lower().strip().split())
    if not normalizada:
        return False
    sin_signos = normalizada.lstrip("¿¡\"'([- ")
    if any(sin_signos.startswith(c) for c in _CONECTORES_SEGUIMIENTO):
        return True
    palabras = [p for p in normalizada.strip("¿?¡!.,;:").split() if p]
    return len(palabras) <= 3


def consulta_recuperacion(pregunta: str, turnos: list[Turno]) -> str:
    """Amplía la consulta de retrieval con el turno anterior si es seguimiento.

    El LLM puede resolver «¿y el par 2?» con el historial del prompt, pero el
    retrieval (Chroma + BM25) necesita la pregunta anterior para encontrar los
    fragmentos correctos.
    """
    if not turnos or not es_seguimiento(pregunta):
        return pregunta
    anterior = turnos[-1].pregunta.strip()
    if not anterior or anterior.lower() == pregunta.lower():
        return pregunta
    return f"{anterior} {pregunta}"


def formatear_historial(
    turnos: list[Turno], *, max_chars_respuesta: int = 500
) -> str:
    """Serializa los turnos previos para el prompt (recorta respuestas largas)."""
    if not turnos:
        return ""
    bloques: list[str] = []
    for turno in turnos:
        respuesta = turno.respuesta.strip()
        if len(respuesta) > max_chars_respuesta:
            respuesta = respuesta[:max_chars_respuesta].rstrip() + "…"
        bloques.append(f"Usuario: {turno.pregunta.strip()}\nAsistente: {respuesta}")
    return "\n\n".join(bloques)


class HistorialConversacion:
    """Memoria conversacional por usuario con límite de N turnos."""

    def __init__(self, max_turns: int = 6) -> None:
        if max_turns < 0:
            raise ValueError("max_turns no puede ser negativo")
        self._max_turns = max_turns
        self._por_usuario: dict[str, deque[Turno]] = {}
        self._lock = threading.Lock()

    @property
    def max_turns(self) -> int:
        return self._max_turns

    @staticmethod
    def _clave(usuario_id: str | int) -> str:
        return str(usuario_id)

    def turnos(self, usuario_id: str | int) -> list[Turno]:
        """Devuelve una copia de los turnos del usuario (del más viejo al último)."""
        with self._lock:
            return list(self._por_usuario.get(self._clave(usuario_id), deque()))

    def agregar_turno(
        self, usuario_id: str | int, pregunta: str, respuesta: str
    ) -> None:
        """Añade un turno y descarta los más viejos si se supera ``max_turns``."""
        if self._max_turns == 0:
            return
        clave = self._clave(usuario_id)
        with self._lock:
            turnos = self._por_usuario.get(clave)
            if turnos is None:
                turnos = deque(maxlen=self._max_turns)
                self._por_usuario[clave] = turnos
            turnos.append(Turno(pregunta=pregunta, respuesta=respuesta))

    def limpiar(self, usuario_id: str | int) -> None:
        """Borra el historial de un usuario concreto."""
        with self._lock:
            self._por_usuario.pop(self._clave(usuario_id), None)

    def limpiar_todo(self) -> None:
        """Borra el historial de todos los usuarios."""
        with self._lock:
            self._por_usuario.clear()
