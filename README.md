# manual-taller-moto-rag

RAG end-to-end sobre el **manual de taller de una motocicleta (PDF)**:

PDF (local `data/manual/` y S3) → extracción (texto + tablas, con página) → chunking con
metadata → embeddings Bedrock (Titan v2, 1024d) → Chroma local → retrieval **MMR** →
respuesta en español con **citas** vía LLM Bedrock configurable → interfaz inicial Telegram
(adaptador), con estructura preparada para migrar a **EC2** y con Supabase pgvector como
fase futura de vector store.

## Flujo de ramas y pruebas locales

`feature/<nombre>` y `fix/<nombre>` → PR a `dev` → PR de `dev` a `main`.
**Solo** un push a `main` (con el contenido de `dev`) despliega en el Lenovo.
Detalle en [`CONTRIBUTING.md`](CONTRIBUTING.md).

Para probar cambios sin desplegar está el entorno local del Acer (`.venv`,
índice `.chroma/` copiado del Lenovo y Ollama de hp): ver
[`docs/dev-local.md`](docs/dev-local.md) y el `Makefile` (`make test`,
`make local-sync-index`, `make local-ask`, `make local-eval`).

## Estado

Fases 0–4 completadas y desplegadas en el Lenovo; F5–F7 en curso. El detalle de
fases, requisitos y decisiones vive en:

- [`docs/SPECS.md`](docs/SPECS.md) — especificaciones realizadas y pendientes.
- [`AGENTS.md`](AGENTS.md) — convenciones, comandos y arquitectura (puertos/adaptadores).
- `.opencode/memory/` — memoria del proyecto para agentes.

## Puesta en marcha

```powershell
# 1. Dependencias (usa el .venv existente de Python 3.14)
pip install -r requirements.txt
pip install -e .

# 2. Configuración
Copy-Item .env.example .env   # rellenar secretos (TELEGRAM_BOT_TOKEN, etc.)

# 3. Tests
python -m pytest
```

## Despliegue y operación (Lenovo)

El repo **no usa runners self-hosted**. Al fusionar `dev` en `main`, el workflow
`Publicar imagen` corre en `ubuntu-latest`, construye la imagen y la publica en
GHCR (`ghcr.io/angeloxxuz1827-bit/manual-taller-moto-rag:latest` y `:sha-<commit>`).

En el Lenovo (`~/Documentos/Personal/angel-alfonso/proyectos/manual-taller-moto/`):

- `.env` local (modo `600`) con `TELEGRAM_BOT_TOKEN` y `TELEGRAM_ALLOWED_CHAT_IDS`.
- `docker login ghcr.io` una vez con un PAT de solo `read:packages`.
- Actualizar el bot: `scripts/deploy-pull.sh` (o timer de systemd). Solo recrea
  `bot` si cambió la imagen; no toca los volúmenes `manual_data`/`chroma_data`.
- Ingesta manual (en el servidor):
  ```bash
  docker compose --env-file .env run --rm -T app scripts/ingest.py --file /runtime/data/GSX_GIXXER250.pdf
  ```
- Consulta manual (en el servidor):
  ```bash
  docker compose --env-file .env run --rm -T app -m manual_taller_rag.interfaces.cli "¿Qué par de apriete lleva el sensor HO2?"
  ```

## Estructura

```
src/manual_taller_rag/
├── config.py        # settings desde .env + construcción de adaptadores
├── storage/         # puertos y adaptadores: local | s3
├── ingestion/       # extractor (PDF) | chunker | pipeline idempotente
├── embeddings/      # bedrock_titan (1024d)
├── vectorstore/     # chroma (V1) | supabase_pgvector (fase futura)
├── retrieval/       # MMR
├── generation/      # prompts + llm (modelo por .env)
├── chat_history.py  # historial de N turnos por usuario
├── rag.py           # orquestación retrieval → respuesta con citas
└── interfaces/      # cli (pruebas) | telegram_adapter
scripts/             # ingest.py | evaluate.py
tests/               # tests + evals/queries.json
data/manual/         # PDF local (no se versiona)
```
