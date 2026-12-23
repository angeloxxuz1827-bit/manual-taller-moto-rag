"""Adaptador de Telegram: bot 24/7 sobre la API HTTP oficial (long polling).

Cada mensaje de texto se responde con la cadena RAG (respuesta en español con
citas). Sin dependencias externas: usa ``urllib`` de la librería estándar.

Uso (servicio ``bot`` del compose o local):
    python -m manual_taller_rag.interfaces.telegram_adapter

Variables:
    TELEGRAM_BOT_TOKEN          obligatoria (secreto, nunca en el repo)
    TELEGRAM_ALLOWED_CHAT_IDS   opcional: ids separados por comas; si está
                                vacío responde a cualquier chat que escriba.
"""

from __future__ import annotations

import json
import logging
import sys
import time
import urllib.error
import urllib.request
from typing import Any

from manual_taller_rag.config import build_rag, load_settings
from manual_taller_rag.interfaces.cli import _formatar_fuentes
from manual_taller_rag.rag import ManualTallerRAG

logger = logging.getLogger(__name__)

TEXTO_AYUDA = (
    "Soy el asistente del manual de taller (Suzuki GSX250/Gixxer 250).\n"
    "Escríbeme una pregunta técnica y te respondo en español con la página del manual.\n"
    "Recuerdo los últimos turnos de nuestra conversación para preguntas de seguimiento.\n"
    "Comandos: /id (ver tu chat id), /limpiar (olvidar la conversación), /ayuda (esta ayuda)."
)

MAX_LARGO_TELEGRAM = 4000


class TelegramError(RuntimeError):
    """Error devuelto por la API de Telegram o de red."""


class TelegramBot:
    """Bot de Telegram por long polling sobre la API HTTP oficial."""

    def __init__(
        self,
        rag: ManualTallerRAG,
        token: str,
        *,
        allowed_chat_ids: set[int] | None = None,
        api_base: str = "https://api.telegram.org",
        poll_timeout: int = 30,
    ) -> None:
        if not token:
            raise ValueError("TELEGRAM_BOT_TOKEN vacío")
        self._rag = rag
        self._token = token
        self._allowed = allowed_chat_ids or set()
        self._api_base = api_base.rstrip("/")
        self._poll_timeout = poll_timeout

    # -- API HTTP -------------------------------------------------------
    def _url(self, metodo: str) -> str:
        return f"{self._api_base}/bot{self._token}/{metodo}"

    def api(
        self,
        metodo: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: int = 30,
    ) -> Any:
        """Llama a un método de la Bot API y devuelve su campo ``result``.

        Nunca incluye la URL (contiene el token) en los mensajes de error.
        """
        datos = json.dumps(payload or {}).encode("utf-8")
        req = urllib.request.Request(
            self._url(metodo),
            data=datos,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                cuerpo = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detalle = exc.read().decode("utf-8", "replace")[:300]
            raise TelegramError(
                f"Telegram rechazó {metodo}: HTTP {exc.code} {detalle}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise TelegramError(f"fallo de red en {metodo}: {exc}") from exc
        if not cuerpo.get("ok"):
            raise TelegramError(f"Telegram rechazó {metodo}: {cuerpo}")
        return cuerpo.get("result")

    def enviar(self, chat_id: int, texto: str) -> None:
        """Envía el texto troceado en mensajes de hasta 4000 caracteres."""
        for i in range(0, max(1, len(texto)), MAX_LARGO_TELEGRAM):
            trozo = texto[i : i + MAX_LARGO_TELEGRAM]
            self.api("sendMessage", {"chat_id": chat_id, "text": trozo})

    # -- lógica de mensajes --------------------------------------------
    def handle_update(self, update: dict[str, Any]) -> tuple[int, str] | None:
        """Devuelve ``(chat_id, texto_a_enviar)`` o ``None`` si se ignora."""
        mensaje = update.get("message") or update.get("edited_message") or {}
        chat = mensaje.get("chat") or {}
        chat_id = chat.get("id")
        texto = mensaje.get("text")
        if not isinstance(chat_id, int) or not isinstance(texto, str) or not texto.strip():
            return None
        if self._allowed and chat_id not in self._allowed:
            logger.info("Mensaje ignorado de chat no autorizado %s", chat_id)
            return None

        pregunta = texto.strip()
        comando = pregunta.split()[0].split("@")[0].lower()
        logger.info(
            "Mensaje de chat %s: %s",
            chat_id,
            comando if comando.startswith("/") else f"pregunta ({len(pregunta)} chars)",
        )
        if comando in {"/start", "/help", "/ayuda"}:
            return chat_id, TEXTO_AYUDA
        if comando == "/id":
            return chat_id, f"Tu chat id es: {chat_id}"
        if comando in {"/limpiar", "/nuevo"}:
            self._rag.limpiar_historial(chat_id)
            return chat_id, "Historial de conversación borrado."

        respuesta = self._rag.answer(pregunta, usuario_id=chat_id)
        texto_respuesta = respuesta.answer
        if respuesta.chunks:
            texto_respuesta += f"\n\nFuentes: {_formatar_fuentes(respuesta.chunks)}"
        return chat_id, texto_respuesta

    # -- bucle 24/7 -----------------------------------------------------
    def run_forever(self) -> None:
        """Long polling infinito; el contenedor se reinicia si muere."""
        try:
            yo = self.api("getMe", timeout=15)
            logger.info("Bot conectado: @%s", yo.get("username"))
        except TelegramError:
            logger.warning("getMe falló; se reintentará en el bucle")

        offset: int | None = None
        while True:
            payload: dict[str, Any] = {"timeout": self._poll_timeout}
            if offset is not None:
                payload["offset"] = offset
            try:
                updates = self.api(
                    "getUpdates", payload, timeout=self._poll_timeout + 15
                ) or []
            except TelegramError as exc:
                logger.warning("Error consultando Telegram: %s", exc)
                time.sleep(5)
                continue

            for update in updates:
                offset = max(offset or 0, int(update.get("update_id", 0)) + 1)
                chat_id = (
                    ((update.get("message") or update.get("edited_message") or {})).get("chat") or {}
                ).get("id")
                try:
                    inicio = time.monotonic()
                    resultado = self.handle_update(update)
                    if resultado:
                        self.enviar(resultado[0], resultado[1])
                        logger.info(
                            "Respondido a chat %s en %.1f s",
                            resultado[0],
                            time.monotonic() - inicio,
                        )
                except Exception:
                    logger.exception("Error procesando update %s", update.get("update_id"))
                    if isinstance(chat_id, int):
                        try:
                            self.enviar(
                                chat_id,
                                "Ocurrió un error al procesar la pregunta. Inténtalo de nuevo.",
                            )
                        except TelegramError:
                            logger.exception("No se pudo avisar del error")


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    settings = load_settings()
    token = settings.telegram_bot_token.strip()
    if not token:
        print("Falta TELEGRAM_BOT_TOKEN", file=sys.stderr)
        return 1
    permitidos = {
        int(valor)
        for valor in settings.telegram_allowed_chat_ids.split(",")
        if valor.strip()
    }
    rag = build_rag(settings)
    bot = TelegramBot(rag, token, allowed_chat_ids=permitidos)
    try:
        bot.run_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
