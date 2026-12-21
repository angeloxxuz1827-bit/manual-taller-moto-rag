"""LLM de generación: Bedrock o Ollama según ``LLM_PROVIDER`` (D-11).

Recibe modelo y URL/región por parámetros: quien construye
(``config.build_rag``) decide; este módulo no lee configuración ni gestiona
credenciales.
"""

from __future__ import annotations

from langchain_aws import ChatBedrock
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_ollama import ChatOllama


def construir_llm(*, model_id: str, region: str) -> BaseChatModel:
    """Devuelve el chat model Bedrock indicado (default: Claude Haiku)."""
    return ChatBedrock(
        model_id=model_id,
        region_name=region,
        model_kwargs={"temperature": 0.0},
    )


def construir_llm_ollama(
    *, base_url: str, model: str, num_ctx: int | None = None
) -> BaseChatModel:
    """Devuelve el chat model Ollama indicado (default: qwen2.5:3b en hp)."""
    return ChatOllama(
        base_url=base_url, model=model, temperature=0.0, num_ctx=num_ctx
    )
