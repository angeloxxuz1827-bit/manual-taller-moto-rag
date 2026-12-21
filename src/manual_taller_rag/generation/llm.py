"""LLM de Bedrock, configurable por ``.env`` (SPECS §1.2, D-10).

Recibe modelo y región por parámetros: quien construye (``config.build_rag``)
decide; este módulo no lee configuración ni gestiona credenciales.
"""

from __future__ import annotations

from langchain_aws import ChatBedrock
from langchain_core.language_models.chat_models import BaseChatModel


def construir_llm(*, model_id: str, region: str) -> BaseChatModel:
    """Devuelve el chat model Bedrock indicado (default: Claude Haiku)."""
    return ChatBedrock(
        model_id=model_id,
        region_name=region,
        model_kwargs={"temperature": 0.0},
    )
