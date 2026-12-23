# Entorno de prueba local (Acer)

Objetivo: probar cambios de retrieval/generación/CLI en el Acer **sin desplegar**
en el Lenovo ni lanzar workflows de GitHub Actions por cada cambio pequeño.

- **Código y `.venv`**: Acer Nitro, `python -m pytest` con el `.venv` existente.
- **Índice Chroma**: `.chroma/` local, copia del volumen
  `manual-taller-moto_chroma_data` del Lenovo (`make local-sync-index`).
- **Embeddings y chat**: Ollama de `hp` (`http://100.98.68.66:11434`, por Tailscale),
  `bge-m3` + `llama3.2:3b`.
- **PDF**: `data/manual/GSX_GIXXER250.pdf` (no versionado).

El servidor del Lenovo solo se usa para el bot 24/7 y el despliegue desde `main`.
Las pruebas reales se hacen aquí.

## Preparar una vez

```bash
cd ~/Documentos/Personal/angel-alfonso/proyectos/manual-taller-moto-rag
make hooks              # instala el pre-push guard de main
make local-sync-index   # baja .chroma/ del Lenovo (≈28 MB, solo lectura)
make test               # suite hermética
```

El `.env` local (no versionado) debe usar los valores equivalentes al compose:

```dotenv
STORAGE_DRIVER=local
LOCAL_DATA_DIR=./data
VECTORSTORE_DRIVER=chroma
CHROMA_PERSIST_DIR=./.chroma
HYBRID_SEARCH=true
EMBEDDINGS_PROVIDER=ollama
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://100.98.68.66:11434
OLLAMA_EMBED_MODEL=bge-m3
OLLAMA_EMBED_NUM_GPU=0
OLLAMA_CHAT_MODEL=llama3.2:3b
OLLAMA_CHAT_NUM_CTX=8192
RETRIEVAL_K=4
MMR_FETCH_K=20
MMR_LAMBDA_MULT=0.85
MEMORY_MAX_TURNS=6
```

## Uso diario

```bash
# Solo retrieval (rápido, sin LLM)
make local-search Q="¿Qué par de apriete lleva el sensor HO2?"

# RAG completo (llama a Ollama en hp)
make local-ask Q="¿Qué par de apriete lleva el sensor HO2?"

# REPL local (sin Telegram)
make local-cli

# Evaluación de retrieval (recall@k / hit@k); por defecto exige hit@k >= 0.90
make local-eval
make local-eval ARGS="--k 6 --json"
```

## Reconstruir el índice local (opcional)

Si cambias el chunking/embeddings o quieres probar una ingesta:

```bash
make local-search Q="..."   # antes asegúrate de tener el PDF en data/manual/
.venv/bin/python scripts/ingest.py --file data/manual/GSX_GIXXER250.pdf --sin-s3
```

La ingesta completa tarda varios minutos (extracción ≈5 min + embeddings en CPU
de hp). Para cambios solo de chat/retrieval no hace falta: basta `make local-sync-index`.

## Qué NO hacer desde local

- No lanzar `publish.yml` para probar cambios pequeños.
- No hacer push a `main` sin autorización: publica una imagen nueva que el Lenovo aplicará.
- La ingesta y la consulta reales se ejecutan localmente en el Lenovo con `docker compose run` (ver README).
- El entorno local no modifica el índice del Lenovo: `local-sync-index` solo lee.
