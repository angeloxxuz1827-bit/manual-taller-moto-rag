"""Tests del pipeline de ingesta end-to-end con un PDF sintético (sin AWS).

Cubre el criterio de la Fase 4: doble ejecución de la ingesta **no duplica**
chunks (los IDs estables del chunker + upsert del adaptador Chroma).
"""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from fakes import EmbeddingsFake

from manual_taller_rag.config import Settings
from manual_taller_rag.ingestion.pipeline import run_ingest
from manual_taller_rag.vectorstore.chroma import ChromaVectorStore


@pytest.fixture()
def pdf_sintetico(tmp_path: Path) -> Path:
    """PDF de 2 páginas generado en el propio test (sin ficheros externos)."""
    ruta = tmp_path / "manual_prueba.pdf"
    with pymupdf.open() as doc:
        for i in (1, 2):
            pagina = doc.new_page()
            pagina.insert_text((72, 72), f"Procedimiento {i}: apriete a 10 N.m en cruz.", fontsize=12)
            pagina.insert_text(
                (72, 100), f"Mantenimiento {i} del motor y chasis de la moto.", fontsize=12
            )
        doc.save(ruta)
    return ruta


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return Settings(
        storage_driver="local",
        local_data_dir=tmp_path / "data",
        chroma_persist_dir=tmp_path / ".chroma",
        chunk_size=500,
        chunk_overlap=50,
    )


def test_ingesta_indexa_y_es_idempotente(
    pdf_sintetico: Path, settings: Settings, tmp_path: Path
) -> None:
    emb = EmbeddingsFake()
    store = ChromaVectorStore(persist_dir=tmp_path / ".chroma", embeddings=emb)

    r1 = run_ingest(pdf_sintetico, settings, embeddings=emb, store=store)
    assert r1.bloques >= 2
    assert r1.chunks >= 2
    assert r1.total_indexados == r1.chunks
    assert r1.subido_remoto is False  # driver local: no hay subida
    primera = store.count()

    # criterio F4: re-ejecutar no duplica
    r2 = run_ingest(pdf_sintetico, settings, embeddings=emb, store=store)
    assert r2.total_indexados == primera
    assert store.count() == primera

    # y el índice busca
    resultado = store.mmr_search("apriete en cruz del motor", k=2, fetch_k=4, lambda_mult=0.5)
    assert resultado
    assert "apriete" in resultado[0].page_content.lower()


def test_ingesta_persiste_el_indice_entre_aperturas(
    pdf_sintetico: Path, settings: Settings, tmp_path: Path
) -> None:
    """El índice debe sobrevivir: se reabre desde disco y sigue contando."""
    emb = EmbeddingsFake()
    store1 = ChromaVectorStore(persist_dir=tmp_path / ".chroma", embeddings=emb)
    run_ingest(pdf_sintetico, settings, embeddings=emb, store=store1)
    total = store1.count()

    store2 = ChromaVectorStore(persist_dir=tmp_path / ".chroma", embeddings=EmbeddingsFake())
    assert store2.count() == total


def test_ingesta_falla_si_no_hay_pdf(settings: Settings, tmp_path: Path) -> None:
    store = ChromaVectorStore(persist_dir=tmp_path / ".chroma", embeddings=EmbeddingsFake())
    with pytest.raises(FileNotFoundError):
        run_ingest(tmp_path / "no_existe.pdf", settings, embeddings=EmbeddingsFake(), store=store)
