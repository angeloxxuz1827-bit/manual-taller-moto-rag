# Especificaciones — manual-taller-moto-rag

- **Congelado el**: 2026-10-22
- **Regla**: cualquier cambio de decisión se anota aquí (y su porqué en `.opencode/memory/memory.md`).
- **Leyenda**: ✅ realizada/decidida · 🚧 en curso · ⬜ pendiente · 🔮 futuro

---

## 1. Especificaciones realizadas (✅ decididas)

### 1.1 Objetivo

RAG end-to-end sobre el manual de taller de una motocicleta en PDF, con etapas **modulares y claramente separadas**: fuente (local + S3) → chunking → embeddings → vector store → retrieval → respuesta. Interfaz inicial Telegram, estructura preparada para migrar a EC2.

### 1.2 Stack (decidido)

| Capa | Elección | Nota |
|---|---|---|
| Lenguaje | Python 3.14 (`.venv` existente) | Compatibilidad de dependencias verificada |
| Orquestación IA | **LangChain 1.x** (+ `langchain-aws`) | API 1.x, no 0.x |
| LLM | **Ollama en hp** (`llama3.2:3b`, por defecto D-11) o AWS Bedrock por `.env` | Bedrock opcional: `anthropic.claude-haiku-4-5-20251001-v1:0` |
| Embeddings | **Ollama `bge-m3`** en hp (1024d, D-11) o AWS Bedrock Titan v2 por `.env` | 1024 dims; cambiarlo ⇒ reindexar |
| Vector store V1 | **ChromaDB local** (persistencia en disco) | |
| Vector store V2 | **Supabase pgvector** | 🔮 Fase 10, fuera de la V1 |
| Storage | **Local en volumen Docker** (V1 sin AWS) o S3 real (boto3) | Bucket `manual-taller-moto-rag-610433739351` ✅ creado 2026-10-22 |
| Extracción PDF | **Híbrida**: texto con PyMuPDF (orden de columnas) + tablas con pdfplumber | D-08: pdfplumber para tablas (PyMuPDF detecta 0). D-09: texto con PyMuPDF (pdfplumber entrelazaba columnas). Imágenes/diagramas fuera de alcance V1 |
| Retrieval | **Híbrido**: vectorial + BM25 (RRF) y selección **MMR** | `k`, `fetch_k`, `lambda_mult`, `HYBRID_SEARCH` configurables (D-13) |
| Citas | **Sí: página/capítulo** | Requiere metadata en chunks |
| Memoria | **Historial de N turnos/usuario** | N inicial = 6 (configurable) |
| Interfaz | **Telegram vía API HTTP oficial** (long polling, adaptador propio, D-06) | El núcleo no depende de Telegram |
| Dependencias | **pip + requirements.txt** | No uv/poetry |
| Docker | **Sí, desde el inicio** (`docker-compose`) | Preparado para EC2 |
| Git | **Init + commits por etapa** | Siempre con aprobación explícita |
| Evaluación | **Set de pruebas de retrieval** | `tests/evals/queries.json` + `scripts/evaluate.py` |
| Memoria del agente | **`.opencode/memory/`** | `INDEX.md` + `memory.md` |
| Idioma de respuesta | **Español** | |

### 1.3 Requisitos funcionales

- **RF-01** El PDF vive en `data/manual/` (origen local) y se almacena en el bucket S3; un driver local permite pruebas sin nube.
- **RF-02** Extracción de texto **y tablas** conservando el **nº de página** de cada elemento.
- **RF-03** Chunking con metadata (página, sección, fuente) e **IDs estables** para re-ingestas sin duplicados.
- **RF-04** Pipeline de ingesta **idempotente** ejecutable por CLI (`scripts/ingest.py`).
- **RF-05** Retrieval **MMR** con parámetros por `.env`.
- **RF-06** Respuesta en **español** con **citas** (página/capítulo) y formato consistente.
- **RF-07** Memoria de conversación: últimos N turnos por usuario de Telegram.
- **RF-08** Doble interfaz: **CLI local** (pruebas) y **adaptador Telegram** (interfaz inicial).
- **RF-09** Toda la configuración por **`.env`** (`.env.example` documenta variables sin secretos).
- **RF-10** **Docker Compose** funcional desde la V1.
- **RF-11** Set de evaluación de retrieval con queries representativas y de borde.

### 1.4 Requisitos no funcionales

- **RNF-01 Modularidad**: puertos (`base.py`) + adaptadores; cambiar proveedor/nube no toca el negocio.
- **RNF-02 Sin secretos en el repo** ni en la memoria del agente.
- **RNF-03 Idempotencia**: re-ingerir no duplica chunks.
- **RNF-04 Sin dependencia del CWD**: paths resueltos desde la raíz del proyecto.
- **RNF-05 Verificabilidad**: cada fase cierra con un criterio de aceptación ejecutable.

### 1.5 Configuración prevista (`.env.example`, crear en Fase 0)

| Variable | Ejemplo / default | Fase |
|---|---|---|
| `AWS_REGION` | `us-east-2` | F1 |
| `S3_BUCKET` | `manual-taller-moto-rag-610433739351` | F1 |
| `STORAGE_DRIVER` | `local` \| `s3` | F1 |
| `LOCAL_DATA_DIR` | `./data` | F1 |
| `BEDROCK_CHAT_MODEL_ID` | `anthropic.claude-haiku-4-5-20251001-v1:0` | F6 |
| `BEDROCK_EMBED_MODEL_ID` | `amazon.titan-embed-text-v2:0` | F4 |
| `EMBEDDINGS_DIMENSIONS` | `1024` | F4 |
| `VECTORSTORE_DRIVER` | `chroma` \| `supabase` | F4/F10 |
| `CHROMA_PERSIST_DIR` | `./.chroma` | F4 |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1200` / `150` (propuesto, ajustar con el PDF real) | F3 |
| `RETRIEVAL_K` / `MMR_FETCH_K` / `MMR_LAMBDA_MULT` | `4` / `20` / `0.85` | F5 |
| `MEMORY_MAX_TURNS` | `6` | F6 |
| `TELEGRAM_BOT_TOKEN` | (secreto, va en `.env` del usuario) | F7 |
| `LOG_LEVEL` | `INFO` | F0 |

---

## 2. Fases de implementación

### Fase 0 — Scaffolding del proyecto ✅ (completada 2026-10-22)

- ✅ `AGENTS.md`, `docs/SPECS.md`, `.opencode/memory/` (INDEX + memory)
- ✅ `git init -b main` + `.gitignore` (excluye `.venv/`, `.env`, PDFs de `data/`, `.chroma/`, `__pycache__/`)
- ✅ `requirements.txt` con **versiones fijadas**: langchain 1.4.7 · langchain-aws 1.9.0 · langchain-chroma 1.1.0 · chromadb 1.5.9 · boto3 1.43.117 · pymupdf 2.0 · pdfplumber 0.11.10 · python-dotenv 1.2.4 · pytest 9.1.1
- ✅ `pyproject.toml` (setuptools, layout `src/`) + instalación editable `pip install -e .` — necesario para que `import manual_taller_rag` funcione sin `PYTHONPATH`
- ✅ `.env.example` (todas las variables de §1.5), `README.md`
- ✅ Estructura `src/manual_taller_rag/` (8 paquetes con `__init__.py`), `scripts/`, `tests/` (+ smoke test), `data/manual/`
- ✅ **Criterio de aceptación verificado**: instalación limpia en Python 3.14 · `import manual_taller_rag` → `OK 0.1.0` · `pytest` → `1 passed`

### Fase 1 — Storage (local + S3) ✅ (completada 2026-10-22)

- ✅ Puerto `StoragePort` (`put_file`, `get_file`, `exists`, `list`, `delete`) + adaptadores `local.py` y `s3.py`; errores **normalizados** (`FileNotFoundError` en ambos) y rechazo de path traversal en local
- ✅ `config.py`: `Settings` (dataclass con todos los valores de `.env.example`) + fábrica `get_storage()` según `STORAGE_DRIVER`; paths relativos resueltos contra la raíz del proyecto
- ✅ **Bucket `manual-taller-moto-rag-610433739351` creado** en `us-east-2` (ARN `arn:aws:s3:::manual-taller-moto-rag-610433739351`)
- ✅ **Criterio de aceptación verificado**: mismo round-trip (subida → descarga con **hash idéntico** → borrado idempotente) para local y S3 real → `5 passed, 1 skipped` (suite local) + `1 passed` (S3)
- ⬜ Pendiente: subir el **PDF real** cuando esté en `data/manual/` (la subida completa vive en `scripts/ingest.py`, Fase 4)
- Nota: `test_s3_round_trip` toca la nube sólo con `RUN_S3_TESTS=1` (fuera de la suite por defecto)

### Fase 2 — Extracción del PDF ✅ (completada 2026-10-22)

- ✅ `extractor.py`: `ExtractedBlock` (`kind` text/table, `content`, `page_number`, `source`, `section` reservado) con bloques en orden de lectura por página
- ✅ Texto de la página **sin** las celdas de sus tablas (filtro por centro de palabras) → sin duplicados (verificado en p.191: 3277 → 1339 chars)
- ✅ Tablas → **Markdown** (D-04): escape de `|`, filas con columnas rellenadas
- ✅ Normalización de símbolos Symbol con `chr()`: `N·m` (U+F0D7) y referencia `→` (U+F046)
- ✅ Parámetro `pages` (1-based) con validación de rango (`ValueError`)
- ✅ **Criterio de aceptación verificado** con el PDF real (`RUN_PDF_TESTS=1`): **p.130** → `| Pieza a apretar | Par de apriete | N·m | kgf-m | lbf-ft |` con valor `5.5` y sin duplicación texto/tabla; **p.116** → torque inline `6.7 N·m (0.68 kgf-m…)` **y orden de lectura de columnas** (columna izquierda completa antes que la derecha; ver revisión D-09). Suite: `25 passed, 1 skipped`
- ✅ Tests: 12 unitarios rápidos (PDF sintético hermético, sin dependencia del manual) + 3 gated con PDF real (torque, orden de columnas, tabla)
- ⬜ Alcance F4: la extracción completa de 626 páginas se ejecuta desde `scripts/ingest.py`
- 📊 **Métrica de extracción completa (real)**: 1654 bloques (623 texto + **1031 tablas**; 390 páginas produjeron bloques de tabla), 623/626 páginas con contenido (3 vacías), 0 PUA restantes, **288 s (≈4,8 min)** tras D-09 (369 s con el extractor previo) → vigilar la calidad de las tablas en F5 (D-05)
- 🔄 **Revisión D-09 (2026-10-22)**: extractor **híbrido** — texto con PyMuPDF + tablas con pdfplumber. Motivo: pdfplumber fusionaba líneas base de columna izquierda/ derecha en páginas a dos columnas y producía texto entrelazado (p.116: «Válvula…Instalación» en la misma línea); PyMuPDF agrupa por bloques y respeta el orden de lectura. Los bboxes de tabla se usan **sin conversión** (ambas librerías: origen arriba-izquierda, unidades en puntos PDF) para excluir celdas del texto
- Nota D-08/D-09: pdfplumber sigue siendo el motor de **tablas**; PyMuPDF es el motor de **texto** (se verificó en p.116/121/144/191 y con tests gated)

### Fase 3 — Chunking ✅ (completada 2026-10-22)

- ✅ `chunker.py`: `chunk_blocks()` → `Document` de LangChain con `RecursiveCharacterTextSplitter` (separadores para español: `["\n\n", "\n", ". ", " ", ""]`), tamaño/solape por config (1200/150) con validación (`overlap < size`)
- ✅ **Tablas atómicas** (D-01): nunca se parten, para conservar la legibilidad de las especificaciones
- ✅ Metadata por chunk: `page`, `source`, `kind`, `chunk_index` (+ `section` si existe) — **nunca `None`** (Chroma rechaza valores nulos)
- ✅ **IDs estables**: `sha256(fuente|página|tipo|índice|contenido)[:32]` → re-ingerir con la misma configuración devuelve los mismos IDs (RNF-03); misma página + mismo contenido = mismo ID (deseado: re-ingesta sin duplicados)
- ✅ Nueva dependencia fijada: `langchain-text-splitters==1.1.3`
- ✅ **Criterio verificado**: metadata en el 100% de los chunks (unitarios + p.130 real con `RUN_PDF_TESTS=1`) y sin pérdida (todo chunk es subcadena de su bloque). Suite: `22 passed, 1 skipped`
- 📊 **Stats completas (626 páginas, re-medidas con el extractor D-09)**: 2021 chunks (990 texto + 1031 tablas) desde 1654 bloques; texto mediana 908 chars (máx 1200); tablas mediana 75 chars (muchos fragmentos pequeños → vigilar calidad en F5/D-05) y máx 10.832 chars ≈ 2.700 tokens (dentro del límite 8192 de Titan v2); 73 tablas >1200 atómicas por diseño; **288 s** de extracción+chunking; IDs: 2021 únicos, **0 duplicados**
- ✅ IDs sin colisiones: el hash incluye el **ordinal del bloque** en su grupo (página, tipo) → dos bloques hermanos idénticos ya no chocan (regresión cubierta por test; Chroma exigiría unicidad)
- ✅ `scripts/preview_chunks.py`: explorar chunks a demanda (`--paginas 116,130` | `1-5` | `todas`, `--n`, `--ancho`) usando el config de `.env`
- ✅ **D-01 cerrado**: 1200/150 validados con estas stats (mediana 910 < 1200; sin pérdidas); reabrir solo si F5 muestra problemas de calidad

### Fase 4 — Embeddings + vector store ✅ (completada 2026-12-21)

- ✅ `embeddings/base.py` (puerto) + `embeddings/bedrock_titan.py` (vía `langchain-aws`, `amazon.titan-embed-text-v2:0`, 1024d, vectores normalizados)
- ✅ `vectorstore/base.py` (puerto) + `vectorstore/chroma.py` (persistencia en disco, upsert por ID, búsqueda MMR)
- ✅ `scripts/ingest.py` + `ingestion/pipeline.py` end-to-end: storage → extract → chunk → embed → index, **idempotente**
- ✅ Adelanto mínimo de F5–F7 para el demo: `retrieval/retriever.py` (MMR), `generation/` (prompt + LLM), `rag.py` (respuesta con citas) e `interfaces/cli.py`
- ✅ Proveedores locales por defecto (D-11): `embeddings/ollama.py` (`bge-m3`, 1024d en hp) y chat `llama3.2:3b` en hp vía `langchain-ollama`; `config.py` decide por `EMBEDDINGS_PROVIDER` / `LLM_PROVIDER` (`ollama` | `bedrock`)
- ✅ `config.py`: fábricas `get_embeddings()`, `get_vectorstore()` y `build_rag()`
- ✅ Flujo de despliegue (D-10 + F8 adelantada): `Dockerfile` + `docker-compose.yml` (imagen `manual-taller-moto-rag`, volúmenes Docker `manual_data` y `chroma_data`; en el Lenovo sólo vive el compose); workflows `ci.yml` (pytest + build de imagen en `ubuntu-latest`), `ingest.yml` y `query.yml` (`workflow_dispatch` en runner `lenovo-moto`, construyen la imagen y ejecutan `docker compose run` sin secretos)
- ✅ **Criterio (2026-12-21)**: ingesta real en el runner con `bge-m3` → 2.021 chunks indexados en `chroma_data`; consulta real («¿Qué par de apriete lleva el sensor HO2?») → «25 N·m, 2.5 kgf-m, 18.5 lbf-ft. (ver página 130)» con fuentes p.125/84/499/130/487/103 (~13 s en contenedor con GPU de hp: 82 % qwen en GPU, bge-m3 en CPU). Idempotencia de re-ingesta cubierta por tests con Chroma real en tmp; doble ingesta real pendiente

### Fase 5 — Retrieval + evaluación ✅ (completada 2026-12-22)

- ✅ `retriever.py` con **MMR** y parámetros por config (`build_retriever` en `config.py` permite sobrescribir `k`, `fetch_k` y `lambda_mult` para evaluar)
- ✅ Retrieval **híbrido** (vectorial + BM25 con RRF + MMR, D-13) y orden del contexto por página/ordinal (D-14)
- ✅ `tests/evals/queries.json`: **22 casos** (20 evaluables + 2 fuera de alcance): pares de apriete, especificaciones, procedimientos, DTC, ABS, una consulta con erratas y dos fuera de alcance (informativo)
- ✅ `src/manual_taller_rag/evaluation.py` + `scripts/evaluate.py`: **hit@k / recall@k**, `--k/--fetch-k/--lambda-mult`, `--json`, `--min-hit` (código 1 si baja del umbral); se ejecuta en local con `make local-eval`
- ✅ Tests `tests/test_evaluation.py` (validación del set, métricas, top-k, salida JSON y umbral). Suite: **74 passed, 5 skipped**
- 📊 **Primera corrida local (k=4, híbrido, índice real del Lenovo)**: **hit@4 95,0 % (19/20)**, **recall@4 84,2 %**. Único fallo: q10 «¿Cómo se retira e instala la rueda trasera?» → recupera p.408/298/409 (sensor de velocidad ABS / cojinete) en vez de p.294/295 (título del manual «rueda trasero»); pendiente de revisar
- ✅ **Criterio / D-05**: umbral de regresión fijado en **hit@4 ≥ 0,90** en `make local-eval`; revisar al ampliar el set

### Fase 6 — Generación + memoria ✅ (completada 2026-12-22)

- ✅ `generation/prompts.py` (contexto con página/ordinal + regla de subsecciones + historial) y `llm.py` (Bedrock u Ollama por `.env`)
- ✅ `chat_history.py`: `HistorialConversacion` en memoria con `Turno(pregunta, respuesta)`, **N turnos por usuario** (`MEMORY_MAX_TURNS=6`), `limpiar`/`limpiar_todo`, aislado por usuario y seguro ante hilos
- ✅ `rag.py`: `answer(pregunta, usuario_id=...)` consulta los turnos del usuario, **expande la consulta de retrieval** si la pregunta es un seguimiento (`consulta_recuperacion`: «¿y el par 2?» → arrastra la pregunta anterior) y pasa el historial reciente al prompt (solo como contexto, no como fuente de datos); guarda el turno al final
- ✅ Interfaces: CLI REPL con memoria de sesión (`usuario_id="cli"`) y comando `limpiar`; Telegram usa el `chat_id` como usuario y añade `/limpiar` (`/nuevo`)
- ✅ Tests: `tests/test_chat_history.py` + casos de memoria en `test_generation_rag.py` y `test_telegram.py`. Suite: **96 passed, 5 skipped**
- ✅ **Criterio verificado (local, 2026-12-22)**: «¿Qué par de apriete lleva el sensor HO2?» → 25 N·m; seguimiento «¿y el sensor ET?» → 9,0 N·m con fuentes p.124/125 (el retrieval arrastra el tema y responde con el turno previo). Memoria en proceso: se pierde al reiniciar (documentado para F9)

### Fase 7 — Interfaces (CLI + Telegram) 🚧 (código listo; falta desplegar con token)

- ✅ `interfaces/cli.py`: CLI y REPL local para pruebas sin Telegram
- ✅ `interfaces/telegram_adapter.py`: bot por **API HTTP oficial de Telegram** (long polling, `urllib` sin dependencias extra); comandos `/start`, `/ayuda`, `/id`; respuestas con `Fuentes: …`; troceo de mensajes >4000 chars; filtro opcional `TELEGRAM_ALLOWED_CHAT_IDS`; reintentos ante errores de red
- ✅ Servicio `bot` en `docker-compose.yml` (`restart: unless-stopped`) y workflow `deploy.yml` (`workflow_dispatch`) que construye la imagen y ejecuta `docker compose up -d bot` en el Lenovo con el token desde GitHub Secrets
- ⬜ Desplegar con `TELEGRAM_BOT_TOKEN` (secreto) y verificar respuesta real en Telegram
- **Criterio**: el bot responde en Telegram usando el RAG completo.

### Fase 8 — Docker ✅ (completada 2026-12-21)

- ✅ `Dockerfile` (`python:3.12-slim`, dependencias fijadas, usuario `appuser`, entrypoint `python`)
- ✅ `docker-compose.yml` (servicios `app` y `bot`; Chroma embebido en V1; datos en volúmenes Docker `manual_data` y `chroma_data`; sin secretos en el YAML)
- ✅ Workflows `ci.yml` (pytest + build de imagen), `ingest.yml` / `query.yml` (`workflow_dispatch` en runner `lenovo-moto`) y `deploy.yml` (push a `main` con guard de contenido desde `dev`; construye imagen y levanta `bot` con `restart: unless-stopped`)
- ✅ **Criterio**: el bot 24/7 corre en el Lenovo con la imagen construida por el workflow y el índice en el volumen Docker (verificado 2026-12-21); la CLI se ejecuta con `docker compose run --rm app`

### Fase 9 — 🔮 Migración a EC2 (futuro)

- Notas de diseño ya previstas: mismo compose; secrets vía entorno; security group restringido; logging a archivo/cloudwatch básico; la memoria N turnos actual es **en memoria** ⇒ en EC2 multi-proceso valorar persistencia (Redis o BD).

### Fase 10 — 🔮 Supabase pgvector (futuro)

- ⬜ `vectorstore/supabase_pgvector.py` sobre el mismo `VectorStorePort`
- ⬜ Migración del índice: re-ingerir desde S3 (los embeddings se recalculan)
- ⬜ Variables nuevas: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` (o conexión Postgres directa)

---

## 3. Decisiones técnicas (abiertas y resueltas)

| # | Decisión | Estado | Nota |
|---|---|---|---|
| D-01 | `CHUNK_SIZE` / `CHUNK_OVERLAP` definitivos | ✅ | **1200/150** validados con stats del PDF real (mediana 908 chars, sin pérdidas); reabrir solo si F5 muestra problemas |
| D-02 | N de turnos de memoria | ✅ | **6** (`MEMORY_MAX_TURNS`), configurable en `.env` |
| D-03 | Umbral de similitud para responder "no lo sé" | ⬜ | Definir tras métricas de F5 |
| D-04 | Formato de tabla dentro de los chunks | ✅ | **Markdown** (`_tabla_a_markdown`: escape de `|`, filas rellenadas) |
| D-05 | Set de queries de evaluación y umbral | ✅ | `tests/evals/queries.json` (22 casos) + `scripts/evaluate.py` (`hit@k`/`recall@k`); baseline local 2026-12-22: hit@4 95,0 % (19/20), recall@4 84,2 %; umbral de regresión **hit@4 ≥ 0,90** en `make local-eval` |
| D-06 | Interfaz Telegram: **API HTTP oficial** (Bot API, long polling) con adaptador propio en `interfaces/telegram_adapter.py` (`urllib`, sin librería externa) | ✅ | Evita depender de una librería de terceros; el núcleo sigue sin conocer Telegram. Token solo por entorno (`TELEGRAM_BOT_TOKEN`) |
| D-07 | Estrategia de despliegue en EC2 (systemd vs compose) | 🔮 | Se decide en F9 |
| D-08 | Motor de extracción: **pdfplumber único** (texto+tablas); PyMuPDF solo en tests/diagnóstico | ⚠️ | Parcialmente superada por D-09: pdfplumber sigue para **tablas** (PyMuPDF `find_tables` 2.0 = 5–8 s/pág sin caché, 0 detecciones; pdfplumber ~0,1 s/pág y detecta tablas en 402/626 páginas); el **texto** pasó a PyMuPDF |
| D-09 | Extracción **híbrida**: texto con PyMuPDF + tablas con pdfplumber; bboxes de tabla sin conversión | ✅ | pdfplumber entrelazaba líneas base de columnas izq/der en páginas a dos columnas (p.116); PyMuPDF agrupa por bloques y respeta el orden de lectura (verificado en p.116/121/144/191). Ambas librerías usan origen arriba-izquierda en puntos PDF → mismo sistema de coordenadas, sin *y-flip* |
| D-10 | **Entrega/despliegue en contenedor**: imagen `manual-taller-moto-rag` construida por los workflows (Dockerfile en el repo); en el Lenovo sólo vive `proyectos/manual-taller-moto/docker-compose.yml`; PDF e índice en volúmenes Docker (`manual_data`, `chroma_data`); ejecución manual (`workflow_dispatch`) en runner **self-hosted `lenovo-moto`** con `docker compose run` (sin secretos, ver D-11) | ✅ | Separa desarrollo (Acer, tests con mocks) de ejecución real (Lenovo). `actions/setup-python` no ofrece 3.12 para Debian 13 y el Lenovo no tiene `pip`/`venv`; el contenedor da Python 3.12 exacto sin ensuciar el host. Chroma embebido en V1; volúmenes Docker en vez de ficheros sueltos. `workflow_dispatch` evita ejecuciones accidentales. `TELEGRAM_BOT_TOKEN` queda para F7 |

| D-11 | **Sin AWS por defecto**: embeddings y chat con **Ollama en hp** (`bge-m3` 1024d; `llama3.2:3b`) y `STORAGE_DRIVER=local` en volumen Docker; Bedrock/S3 quedan como alternativas configurables (`EMBEDDINGS_PROVIDER`, `LLM_PROVIDER`, `STORAGE_DRIVER`) | ✅ | Evita depender de credenciales/coste AWS (las claves disponibles no tenían permisos del proyecto). hp ya expone Ollama en Tailscale `100.98.68.66:11434`; GPU de hp parcialmente ocupada por `whisper.service` (~830 MiB) → modelos en CPU (`bge-m3` ~165 ms/texto; ingesta ~6 min). Cambiar de modelo/proveedor de embeddings obliga a reindexar. Chat `llama3.2:3b` por seguir mejor las instrucciones en español y no mezclar fragmentos (qwen2.5:3b fallaba); MMR `lambda=0.85` y `k=4` para priorizar relevancia |
| D-12 | **Servicio 24/7**: servicio `bot` en `docker-compose.yml` con `restart: unless-stopped`, desplegado por `deploy.yml` (`workflow_dispatch`, runner `lenovo-moto`) con `docker compose up -d bot`; `TELEGRAM_BOT_TOKEN` desde GitHub Secrets inyectado por entorno al arrancar (no está en el compose ni en el repo) | ✅ | El bot debe quedar `Up` como cualquier servicio; Docker lo reinicia tras caídas/reboot. El token queda en la config del contenedor Docker en el host (no en un archivo del proyecto) |
| D-13 | **Retrieval híbrido**: vectorial (bge-m3) + léxico **BM25** en Python puro (minúsculas, sin acentos, stopwords, conserva códigos `C13`/`P0105`) fusionados con **RRF** y seleccionados con **MMR**; `HYBRID_SEARCH=false` vuelve a solo vectorial | ✅ | La búsqueda solo vectorial perdía códigos cortos de avería (DTC C13 → p.74 no entraba en top-4). BM25 se construye en memoria sobre los 2.021 chunks (sin reindexar ni dependencias); la relevancia para MMR usa el score RRF normalizado |
| D-14 | **Orden del contexto**: `construir_contexto` ordena los fragmentos por `(page, chunk_index)` (orden del manual) antes de armar el prompt | ✅ | Procedimientos que cruzan páginas (pasos 1-2 al final de p.308 y 3-6 al inicio de p.309) quedan contiguos y el modelo no mezcla subsecciones (verificado en #13 ajuste de cadena) |
| D-15 | **Memoria de conversación**: historial en memoria por usuario (últimos N=6 turnos), `HistorialConversacion`; el prompt recibe el historial solo para resolver referencias y el retrieval amplía la consulta si la pregunta es seguimiento (heurística de conectores/pocas palabras) | ✅ | `chat_history.py` + `rag.answer(pregunta, usuario_id=...)`; Telegram usa `chat_id` y CLI `"cli"`; `/limpiar` (y `limpiar` en REPL) borra el historial. En F9 (EC2 multi-proceso) habrá que persistirlo |

---

## 4. Riesgos conocidos

- **Imágenes/diagramas** del manual quedan fuera del alcance V1 (solo texto+tablas).
- **Coste de ingesta**: 1024 dims por chunk en Bedrock; dimensionar según nº de páginas.
- **Cambio de modelo de embeddings** ⇒ reindex completo (F4 debe permitir reconstrucción total).
- **Errores de extracción** en PDFs con columnas/tablas complejas ⇒ mitigar con tests sobre el PDF real (F2).
- **Memoria en memoria**: no sobrevive reinicios; aceptable en V1, revisar en F9.
