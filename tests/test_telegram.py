"""Tests del adaptador de Telegram: manejo de mensajes y troceo (sin red)."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.documents import Document

from manual_taller_rag.config import Settings
from manual_taller_rag.interfaces import telegram_adapter
from manual_taller_rag.interfaces.telegram_adapter import (
    TEXTO_AYUDA,
    TelegramBot,
)
from manual_taller_rag.rag import RespuestaRAG


class _RagFalso:
    """Registra preguntas y devuelve una respuesta fija con cita."""

    def __init__(self) -> None:
        self.preguntas: list[str] = []
        self.usuarios: list[str | int | None] = []
        self.limpiados: list[str | int] = []

    def answer(
        self, pregunta: str, usuario_id: str | int | None = None
    ) -> RespuestaRAG:
        self.preguntas.append(pregunta)
        self.usuarios.append(usuario_id)
        chunk = Document(
            page_content="Sensor HO2: 25 N·m",
            metadata={"page": 130, "kind": "table"},
        )
        return RespuestaRAG(answer="El sensor HO2 lleva 25 N·m (p. 130).", chunks=[chunk])

    def limpiar_historial(self, usuario_id: str | int) -> None:
        self.limpiados.append(usuario_id)


def _update(texto: str, chat_id: int = 42, update_id: int = 1) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "message": {"chat": {"id": chat_id}, "text": texto},
    }


@pytest.fixture()
def bot() -> TelegramBot:
    return TelegramBot(_RagFalso(), "123:token-falso")


def test_start_responde_ayuda(bot: TelegramBot) -> None:
    assert bot.handle_update(_update("/start")) == (42, TEXTO_AYUDA)


def test_id_devuelve_chat_id(bot: TelegramBot) -> None:
    assert bot.handle_update(_update("/id")) == (42, "Tu chat id es: 42")


def test_pregunta_llama_al_rag_con_chat_id_y_anade_fuentes(bot: TelegramBot) -> None:
    resultado = bot.handle_update(_update("¿Qué par lleva el sensor HO2?"))
    assert resultado is not None
    chat_id, texto = resultado
    assert chat_id == 42
    assert "25 N·m (p. 130)" in texto
    assert "Fuentes: p.130 (tabla)" in texto
    assert bot._rag.usuarios == [42]  # type: ignore[attr-defined]


def test_limpiar_borra_historial_del_chat(bot: TelegramBot) -> None:
    resultado = bot.handle_update(_update("/limpiar"))
    assert resultado == (42, "Historial de conversación borrado.")
    assert bot._rag.limpiados == [42]  # type: ignore[attr-defined]


def test_mensaje_sin_texto_se_ignora(bot: TelegramBot) -> None:
    update = {"update_id": 2, "message": {"chat": {"id": 42}}}
    assert bot.handle_update(update) is None


def test_chat_no_autorizado_se_ignora() -> None:
    rag = _RagFalso()
    bot = TelegramBot(rag, "123:token-falso", allowed_chat_ids={7})
    assert bot.handle_update(_update("hola", chat_id=99)) is None
    assert rag.preguntas == []
    assert bot.handle_update(_update("hola", chat_id=7)) is not None
    assert rag.preguntas == ["hola"]


def test_enviar_trocea_mensajes_largos(bot: TelegramBot) -> None:
    llamadas: list[tuple[str, dict[str, Any]]] = []

    def api_falsa(metodo: str, payload: dict[str, Any] | None = None, *, timeout: int = 30) -> Any:
        llamadas.append((metodo, payload or {}))
        return []

    bot.api = api_falsa  # type: ignore[method-assign]
    bot.enviar(42, "a" * 9000)

    assert [metodo for metodo, _ in llamadas] == ["sendMessage"] * 3
    assert [len(payload["text"]) for _, payload in llamadas] == [4000, 4000, 1000]
    assert all(payload["chat_id"] == 42 for _, payload in llamadas)


def test_main_sin_token_devuelve_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        telegram_adapter, "load_settings", lambda: Settings(telegram_bot_token="")
    )
    assert telegram_adapter.main() == 1


def test_constructor_rechaza_token_vacio() -> None:
    with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
        TelegramBot(_RagFalso(), "")
