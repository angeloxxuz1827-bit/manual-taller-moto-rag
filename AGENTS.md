# AGENTS.md — manual-taller-moto-rag

## Qué es este proyecto

RAG end-to-end sobre el **manual de taller de una motocicleta (PDF)**. Flujo principal:

```
PDF (data/manual/ y S3)
  → extracción (texto + tablas, con nº de página)
  → chunking con metadata (página / sección / fuente)
  → embeddings Bedrock (Titan Text Embed v2, 1024 dimensiones)
  → vector store (Chroma local en V1; Supabase pgvector en fase futura)
  → retrieval MMR
  → respuesta en español con citas (página/capítulo) vía LLM Bedrock configurable
  → interfaz inicial Telegram (adaptador sobre la librería propia del usuario)
     con estructura preparada para migrar a EC2
```

## Documentos de contexto (leer antes de tocar nada)

1. `docs/SPECS.md` — especificaciones **realizadas (✓)** y **pendientes**, organizadas por fases (F0–F10).
2. `.opencode/memory/INDEX.md` — índice de la memoria del proyecto; cargar solo los archivos que indique.

Si ambos entran en conflicto, **manda `docs/SPECS.md`** y avisar al usuario.

## Arquitectura: puertos y adaptadores

- Cada capa define su **interfaz** en `base.py` (puerto): `storage`, `embeddings`, `vectorstore`.
- Las implementaciones concretas (adaptadores) se eligen por **variable de entorno** vía `config.py`.
- **Regla:** salvo `config.py` (o su factory), ninguna capa importa un adaptador concreto.
- Cambiar de proveedor o de nube **no debe** tocar la lógica de negocio (ingest, retrieval, generación).
- `interfaces/` solo traduce entradas/salidas externas (Telegram, CLI) al núcleo RAG. El núcleo no conoce Telegram.

## Mapa del proyecto

| Ruta | Responsabilidad |
|---|---|
| `src/manual_taller_rag/config.py` | Settings leídos de `.env`; construcción de adaptadores |
| `src/manual_taller_rag/storage/` | `base.py` (puerto), `local.py`, `s3.py` |
| `src/manual_taller_rag/ingestion/` | `extractor.py` (PDF texto+tablas), `chunker.py`, `pipeline.py` (idempotente) |
| `src/manual_taller_rag/embeddings/` | `base.py`, `bedrock_titan.py` (1024d) |
| `src/manual_taller_rag/vectorstore/` | `base.py`, `chroma.py`, `supabase_pgvector.py` (stub, fase futura) |
| `src/manual_taller_rag/retrieval/` | `retriever.py` (MMR, parámetros por config) |
| `src/manual_taller_rag/generation/` | `prompts.py`, `llm.py` (modelo por `.env`) |
| `src/manual_taller_rag/chat_history.py` | Historial de N turnos por usuario |
| `src/manual_taller_rag/rag.py` | Cadena orquestadora: retrieval → respuesta con citas |
| `src/manual_taller_rag/interfaces/` | `cli.py` (pruebas locales), `telegram_adapter.py` |
| `scripts/` | `ingest.py`, `evaluate.py` |
| `tests/` | Tests + `evals/queries.json` (set de evaluación) |
| `data/manual/` | PDF local (origen en desarrollo) |
| `docs/SPECS.md` | Especificaciones realizadas y pendientes |

## Comandos

```powershell
# Instalación (usar el .venv existente de Python 3.14; NO recrearlo)
pip install -r requirements.txt

# Ingesta (local → S3 → indexar) — habilitado en Fase 4
python scripts/ingest.py --file data/manual/<manual>.pdf

# Evaluación de retrieval — habilitado en Fase 5
python scripts/evaluate.py

# Tests (gated: RUN_PDF_TESTS=1 → tests contra el PDF real; RUN_S3_TESTS=1 → round-trip S3 real)
python -m pytest

# REPL local sin Telegram — habilitado en Fase 7
python -m manual_taller_rag.interfaces.cli

# Evaluación de retrieval — habilitado en Fase 5
python scripts/evaluate.py

# Tests (gated: RUN_PDF_TESTS=1 → tests contra el PDF real; RUN_S3_TESTS=1 → round-trip S3 real)
python -m pytest

# Atajos en local (Acer) — ver docs/dev-local.md
make test && make hooks
make local-sync-index                     # copia .chroma/ del Lenovo (solo lectura)
make local-ask Q="¿Qué par lleva el sensor HO2?"
make local-eval                           # hit@k >= 0.90 por defecto
```

> Los comandos se activan conforme se completan las fases; el estado vive en `docs/SPECS.md`.

## Convenciones

- **Python 3.14** con el `.venv` existente; no recrearlo sin pedirlo.
- Dependencias solo vía `requirements.txt` (pip). Toda dependencia nueva se añade ahí.
- **LangChain 1.x** (API actual). No copiar ejemplos de 0.x (`LLMChain`, `from_documents` antiguo, etc.).
- **Secrets**: únicamente `.env` (nunca en el repo ni en la memoria). `.env.example` documenta variables **sin valores**.
- Type hints en todo el código público; docstrings breves en español.
- Idioma: código/comentarios/docstrings en español; **las respuestas del RAG al usuario, en español**.
- **Ingesta idempotente**: IDs estables por chunk (hash de contenido + página) o borrar/reindexar antes de re-ingerir. Sin duplicados en Chroma.
- **Paths**: resolver desde la raíz del proyecto, jamás depender del CWD.
- Guardar en metadata de cada chunk lo necesario para **citar** (página, sección) y para **depurar** (id, fuente).

## Reglas de trabajo (aprobaciones)

Requieren **aprobación explícita del usuario** antes de ejecutarse:

- Commits, pushes, merges y cualquier operación git destructiva.
- Creación o modificación de recursos cloud (bucket S3, modelos Bedrock, EC2, Supabase).
- Borrado o sobrescritura de archivos ajenos a los aprobados.

Procedimiento estándar:

1. Analizar e investigar (solo lectura) antes de proponer.
2. Proponer el plan mínimo y esperar aprobación.
3. Tras un cambio aprobado, ejecutar la **menor verificación relevante** (pytest, script de ingesta, comando suelto).
4. Actualizar `docs/SPECS.md` (✓/pendiente) y la memoria si hay decisiones nuevas.

## Flujo de ramas y pruebas locales (2026-12-22)

- **Ramas**: `feature/<tema>` o `fix/<tema>` → PR a `dev` → PR de `dev` a `main`.
  Nunca push directo a `main` ni a `dev`. Detalle en `CONTRIBUTING.md`.
- **Despliegue**: solo un push a `main` dispara `publish.yml` (contenido de `main`
  debe coincidir con `origin/dev`), que construye y publica la imagen en GHCR;
  el Lenovo la descarga con `scripts/deploy-pull.sh` (sin runners self-hosted).
  `make hooks` bloquea push directo a `main`.
- **Probar en local siempre** (Acer): `make test`, `make local-eval`,
  `make local-ask Q="…"`, `make local-cli`; índice `.chroma/` copiado del Lenovo con
  `make local-sync-index`; Ollama en hp. Ver `docs/dev-local.md`.
- **No desplegar para probar** ni publicar imagen por cambios pequeños; `main`
  solo con autorización explícita. La ingesta/consulta se ejecutan localmente en
  el Lenovo con `docker compose run` (ver README).

## Respaldo (2026-12-22)

Siguiendo la guía `hp:/mnt/respaldos/README.md` (dos copias de cada proyecto,
autocontenido, sin secretos, permisos `yuyo:respaldo 770/660`):

- **Copia 1 (hp)**: `/home/yuyo/Documentos/Personal/angel-alfonso/manual-taller-moto/{backups,source,docker-compose.yml}`.
- **Copia 2 (disco externo)**: `/mnt/respaldos/angel-lenovo-debian/manual-taller-moto/{backups,source,docker-compose.yml}` (espejo que hace `backup-disk.sh` en hp).
- **Script primario (Lenovo)**: `~/.local/bin/manual-taller-moto-backup.sh` + timer de usuario
  `manual-taller-moto-backup.timer` (diario **03:30 Bogotá**, `Persistent=true`):
  despierta hp si no responde, copia Chroma **en caliente** con la API de backup de sqlite
  (sin parar el bot) + segmentos, empaqueta el volumen `manual_data` (PDF), hace `rsync`
  de `backups/` (retención 7 días) y `source/` (snapshot del clon local `source-repo` con
  `COMMIT.txt` del commit desplegado) y de `docker-compose.yml`. Sin `.env` ni secretos.
- **Segunda copia**: `hp:~/.local/bin/backup-disk.sh` (`backup-disk.timer`, 04:00 Bogotá)
  espeja con `--delete` la copia de hp al disco externo.
- **Verificado** (2026-12-22): `sha256sum -c` OK en hp y disco, `gzip -t` OK, 2.021 chunks
  restaurados desde el tar de Chroma, SHA-256 del PDF restaurado idéntico al original,
  permisos `yuyo:respaldo` 770/660. Pasos de restauración en el `README.md` del disco.
- **Regla al tocar respaldos**: cada vez que se añada o modifique algo del respaldo hay que
  actualizar **ambos** archivos — `~/Sistema/AGENTS.md` (sección `## Respaldos (/backup)`) y
  `~/.config/opencode/commands/backup.md` — además del inventario en
  `hp:/mnt/respaldos/README.md`.

## Estado actual

**Fases 0–8 completadas** (F7 verificada en Telegram el 2026-12-23; bot 24/7 en Lenovo;
F5 evaluación y F6 memoria cerradas el 2026-12-22), con **respaldo en dos copias**
configurado (Lenovo → hp + disco externo). Suite local: `96 passed, 5 skipped`; baseline
retrieval híbrido hit@4 95,0 % (19/20) y recall@4 84,2 % con el set de 22 casos.
`dev` publicado en `origin/dev` (commit `b1f5873`); `main`/producción en `c700cd2`
(release #2 con GHCR + pull-deploy). Pendientes: revisión q10/D-03; F9 (EC2) y F10
(Supabase pgvector) futuras. Detalle vivo en `docs/SPECS.md` y `.opencode/memory/memory.md`.
