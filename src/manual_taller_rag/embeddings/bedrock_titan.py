"""Adaptador de embeddings: Amazon Titan Text Embeddings v2 vía ``langchain-aws``.

- Modelo ``amazon.titan-embed-text-v2:0`` con **1024 dimensiones** (SPECS §1.2:
  cambiar el modelo o sus dimensiones obliga a reindexar todo el índice).
- Las credenciales las resuelve boto3 (variables de entorno / perfil AWS):
  este adaptador no gestiona secretos.
"""

from __future__ import annotations

from langchain_aws import BedrockEmbeddings

from manual_taller_rag.embeddings.base import EmbeddingsPort


class BedrockTitanEmbeddings(EmbeddingsPort):
    """Embeddings Titan v2 (1024d) contra AWS Bedrock."""

    def __init__(self, *, model_id: str, region: str, dimensions: int = 1024) -> None:
        self._modelo = BedrockEmbeddings(
            model_id=model_id,
            region_name=region,
            dimensions=dimensions,
            model_kwargs={"normalize": True},
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._modelo.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._modelo.embed_query(text)
