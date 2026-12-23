"""Configuración del proyecto: lectura de ``.env`` y fábrica de adaptadores.

Todos los valores provienen de variables de entorno (ver ``.env.example``);
los paths relativos se resuelven contra la raíz del proyecto, nunca contra
el directorio de trabajo actual (RNF-04).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from manual_taller_rag.chat_history import HistorialConversacion
from manual_taller_rag.embeddings.base import EmbeddingsPort
from manual_taller_rag.embeddings.bedrock_titan import BedrockTitanEmbeddings
from manual_taller_rag.embeddings.ollama import OllamaEmbeddingsAdapter
from manual_taller_rag.generation.llm import construir_llm, construir_llm_ollama
from manual_taller_rag.rag import ManualTallerRAG
from manual_taller_rag.retrieval.retriever import MMRRetriever
from manual_taller_rag.storage.base import StoragePort
from manual_taller_rag.storage.local import LocalStorage
from manual_taller_rag.storage.s3 import S3Storage
from manual_taller_rag.vectorstore.base import VectorStorePort
from manual_taller_rag.vectorstore.chroma import ChromaVectorStore

#: Raíz del repo: ``src/manual_taller_rag/config.py`` → sube 3 niveles.
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


def _env_int(name: str, default: int) -> int:
    return int(_env(name, str(default)))


def _env_float(name: str, default: float) -> float:
    return float(_env(name, str(default)))


def _env_bool(name: str, default: bool) -> bool:
    valor = os.getenv(name)
    if valor is None:
        return default
    return valor.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def _resolve(path_str: str) -> Path:
    """Resuelve un path relativo contra la raíz del proyecto."""
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


@dataclass(frozen=True)
class Settings:
    """Ajustes vigentes. Los defaults coinciden con ``.env.example``."""

    # AWS / Bedrock
    aws_region: str = field(default_factory=lambda: _env("AWS_REGION", "us-east-2"))
    bedrock_chat_model_id: str = field(
        default_factory=lambda: _env(
            "BEDROCK_CHAT_MODEL_ID", "anthropic.claude-haiku-4-5-20251001-v1:0"
        )
    )
    bedrock_embed_model_id: str = field(
        default_factory=lambda: _env("BEDROCK_EMBED_MODEL_ID", "amazon.titan-embed-text-v2:0")
    )
    embeddings_dimensions: int = field(
        default_factory=lambda: _env_int("EMBEDDINGS_DIMENSIONS", 1024)
    )

    # Proveedores de embeddings y LLM (D-11): ollama (hp) por defecto | bedrock
    embeddings_provider: str = field(
        default_factory=lambda: _env("EMBEDDINGS_PROVIDER", "ollama")
    )
    llm_provider: str = field(default_factory=lambda: _env("LLM_PROVIDER", "ollama"))
    ollama_base_url: str = field(
        default_factory=lambda: _env("OLLAMA_BASE_URL", "http://100.98.68.66:11434")
    )
    ollama_embed_model: str = field(default_factory=lambda: _env("OLLAMA_EMBED_MODEL", "bge-m3"))
    ollama_embed_num_gpu: int = field(
        default_factory=lambda: _env_int("OLLAMA_EMBED_NUM_GPU", 0)
    )
    ollama_chat_model: str = field(
        default_factory=lambda: _env("OLLAMA_CHAT_MODEL", "llama3.2:3b")
    )
    ollama_chat_num_ctx: int = field(
        default_factory=lambda: _env_int("OLLAMA_CHAT_NUM_CTX", 8192)
    )

    # Storage (Fase 1)
    storage_driver: str = field(default_factory=lambda: _env("STORAGE_DRIVER", "local"))
    s3_bucket: str = field(
        default_factory=lambda: _env("S3_BUCKET", "manual-taller-moto-rag-610433739351")
    )
    local_data_dir: Path = field(
        default_factory=lambda: _resolve(_env("LOCAL_DATA_DIR", "data"))
    )

    # Vector store
    vectorstore_driver: str = field(default_factory=lambda: _env("VECTORSTORE_DRIVER", "chroma"))
    hybrid_search: bool = field(default_factory=lambda: _env_bool("HYBRID_SEARCH", True))
    chroma_persist_dir: Path = field(
        default_factory=lambda: _resolve(_env("CHROMA_PERSIST_DIR", ".chroma"))
    )

    # Chunking
    chunk_size: int = field(default_factory=lambda: _env_int("CHUNK_SIZE", 1200))
    chunk_overlap: int = field(default_factory=lambda: _env_int("CHUNK_OVERLAP", 150))

    # Retrieval (MMR)
    # RETRIEVAL_K=4: menos fragmentos ruidosos; el 3B responde mas enfocado
    retrieval_k: int = field(default_factory=lambda: _env_int("RETRIEVAL_K", 4))
    mmr_fetch_k: int = field(default_factory=lambda: _env_int("MMR_FETCH_K", 20))
    # MMR: priorizar relevancia (0.85) evita colar fragmentos de otro tema
    mmr_lambda_mult: float = field(
        default_factory=lambda: _env_float("MMR_LAMBDA_MULT", 0.85)
    )

    # Memoria de conversación
    memory_max_turns: int = field(default_factory=lambda: _env_int("MEMORY_MAX_TURNS", 6))

    # Telegram / general
    telegram_bot_token: str = field(default_factory=lambda: _env("TELEGRAM_BOT_TOKEN", ""))
    telegram_allowed_chat_ids: str = field(
        default_factory=lambda: _env("TELEGRAM_ALLOWED_CHAT_IDS", "")
    )
    log_level: str = field(default_factory=lambda: _env("LOG_LEVEL", "INFO"))


def load_settings() -> Settings:
    """Carga ``.env`` (si existe, sin pisar el entorno) y devuelve los ajustes."""
    load_dotenv(PROJECT_ROOT / ".env")
    return Settings()


def get_storage(settings: Settings | None = None) -> StoragePort:
    """Devuelve el adaptador de storage indicado por ``STORAGE_DRIVER``."""
    cfg = settings if settings is not None else load_settings()
    if cfg.storage_driver == "local":
        return LocalStorage(cfg.local_data_dir)
    if cfg.storage_driver == "s3":
        return S3Storage(bucket=cfg.s3_bucket, region=cfg.aws_region)
    raise ValueError(
        f"STORAGE_DRIVER desconocido: {cfg.storage_driver!r} (esperado 'local' o 's3')"
    )


def get_embeddings(settings: Settings | None = None) -> EmbeddingsPort:
    """Devuelve el adaptador de embeddings según ``EMBEDDINGS_PROVIDER``."""
    cfg = settings if settings is not None else load_settings()
    if cfg.embeddings_provider == "ollama":
        return OllamaEmbeddingsAdapter(
            base_url=cfg.ollama_base_url,
            model=cfg.ollama_embed_model,
            num_gpu=cfg.ollama_embed_num_gpu,
        )
    if cfg.embeddings_provider == "bedrock":
        return BedrockTitanEmbeddings(
            model_id=cfg.bedrock_embed_model_id,
            region=cfg.aws_region,
            dimensions=cfg.embeddings_dimensions,
        )
    raise ValueError(
        f"EMBEDDINGS_PROVIDER desconocido: {cfg.embeddings_provider!r} "
        "(esperado 'ollama' o 'bedrock')"
    )


def get_vectorstore(
    settings: Settings | None = None, embeddings: EmbeddingsPort | None = None
) -> VectorStorePort:
    """Devuelve el adaptador de vector store indicado por ``VECTORSTORE_DRIVER``."""
    cfg = settings if settings is not None else load_settings()
    emb = embeddings if embeddings is not None else get_embeddings(cfg)
    if cfg.vectorstore_driver == "chroma":
        return ChromaVectorStore(
            persist_dir=cfg.chroma_persist_dir,
            embeddings=emb,
            hybrid_search=cfg.hybrid_search,
        )
    if cfg.vectorstore_driver == "supabase":
        raise NotImplementedError(
            "Supabase pgvector es la Fase 10: usa VECTORSTORE_DRIVER=chroma en V1"
        )
    raise ValueError(
        f"VECTORSTORE_DRIVER desconocido: {cfg.vectorstore_driver!r} (esperado 'chroma')"
    )


def build_retriever(
    settings: Settings | None = None,
    *,
    k: int | None = None,
    fetch_k: int | None = None,
    lambda_mult: float | None = None,
) -> MMRRetriever:
    """Construye el retriever MMR; permite sobrescribir parámetros (evaluación)."""
    cfg = settings if settings is not None else load_settings()
    store = get_vectorstore(cfg)
    return MMRRetriever(
        store,
        k=cfg.retrieval_k if k is None else k,
        fetch_k=cfg.mmr_fetch_k if fetch_k is None else fetch_k,
        lambda_mult=cfg.mmr_lambda_mult if lambda_mult is None else lambda_mult,
    )


def build_rag(settings: Settings | None = None) -> ManualTallerRAG:
    """Construye la cadena RAG completa (retriever MMR + LLM) según ``.env``."""
    cfg = settings if settings is not None else load_settings()
    retriever = build_retriever(cfg)
    if cfg.llm_provider == "ollama":
        llm = construir_llm_ollama(
            base_url=cfg.ollama_base_url,
            model=cfg.ollama_chat_model,
            num_ctx=cfg.ollama_chat_num_ctx,
        )
    elif cfg.llm_provider == "bedrock":
        llm = construir_llm(model_id=cfg.bedrock_chat_model_id, region=cfg.aws_region)
    else:
        raise ValueError(
            f"LLM_PROVIDER desconocido: {cfg.llm_provider!r} (esperado 'ollama' o 'bedrock')"
        )
    return ManualTallerRAG(
        retriever, llm, history=HistorialConversacion(cfg.memory_max_turns)
    )
