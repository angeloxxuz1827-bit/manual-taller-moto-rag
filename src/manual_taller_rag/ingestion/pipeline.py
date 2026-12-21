"""Pipeline de ingesta end-to-end e idempotente (RF-01, RF-04, RNF-03).

Orquesta: PDF → copia al storage remoto (si el driver es S3) → extracción →
chunking → embeddings → indexado con los **IDs estables** del chunker.

Re-ejecutar con el mismo PDF y configuración **no duplica** chunks: los IDs
ya indexados se actualizan en sitio (upsert). Si cambia ``CHUNK_SIZE`` u otra
configuración que altere los IDs, el índice crecerá con los chunks nuevos
(usar ``VectorStorePort.delete_all`` para reconstrucciones totales).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from manual_taller_rag.config import Settings, get_embeddings, get_storage, get_vectorstore
from manual_taller_rag.embeddings.base import EmbeddingsPort
from manual_taller_rag.ingestion.chunker import chunk_blocks
from manual_taller_rag.ingestion.extractor import extract_blocks
from manual_taller_rag.vectorstore.base import VectorStorePort

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResultadoIngesta:
    """Métricas de una ejecución de ingesta."""

    bloques: int
    chunks: int
    subido_remoto: bool
    total_indexados: int


def run_ingest(
    pdf: Path,
    settings: Settings,
    *,
    upload_remote: bool = True,
    embeddings: EmbeddingsPort | None = None,
    store: VectorStorePort | None = None,
) -> ResultadoIngesta:
    """Indexa un PDF en el vector store configurado.

    Args:
        pdf: ruta local del PDF (p. ej. ``data/manual/GSX_GIXXER250.pdf``).
        settings: ajustes vigentes (chunking, storage, embeddings, vector store).
        upload_remote: con driver S3, sube también el PDF al bucket como
            ``manual/<nombre>`` (se omite si ya existe).
        embeddings: puerto de embeddings; ``None`` ⇒ el de ``settings``.
        store: vector store destino; ``None`` ⇒ el de ``settings``.

    Raises:
        FileNotFoundError: si ``pdf`` no existe.
    """
    if not pdf.is_file():
        raise FileNotFoundError(f"No existe el PDF: {pdf}")

    # 1) Copia del PDF al storage remoto (S3) si procede (RF-01)
    subido = False
    storage = get_storage(settings)
    key = f"manual/{pdf.name}"
    if upload_remote and settings.storage_driver == "s3":
        if storage.exists(key):
            logger.info("PDF ya presente en el storage como %s (no se resube)", key)
        else:
            logger.info("Subiendo %s al bucket como %s ...", pdf.name, key)
            storage.put_file(key, pdf)
            subido = True

    # 2) Extracción + chunking
    logger.info("Extrayendo bloques de %s (el manual completo tarda ~5 min) ...", pdf.name)
    bloques = extract_blocks(pdf)
    logger.info("Bloques extraídos: %d", len(bloques))

    chunks = chunk_blocks(
        bloques, chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap
    )
    logger.info(
        "Chunks: %d (chunk_size=%d, overlap=%d)",
        len(chunks),
        settings.chunk_size,
        settings.chunk_overlap,
    )

    # 3) Embeddings + indexado idempotente (upsert por ID estable)
    emb = embeddings if embeddings is not None else get_embeddings(settings)
    store_ = store if store is not None else get_vectorstore(settings, emb)

    antes = store_.count()
    store_.add_documents(chunks, ids=[c.id for c in chunks])  # type: ignore[arg-type]
    despues = store_.count()
    nuevos = despues - antes
    if nuevos != len(chunks):
        logger.info(
            "Upsert: %d chunks (de los cuales %d ya estaban indexados, %d nuevos)",
            len(chunks),
            len(chunks) - nuevos,
            nuevos,
        )

    return ResultadoIngesta(
        bloques=len(bloques),
        chunks=len(chunks),
        subido_remoto=subido,
        total_indexados=despues,
    )
