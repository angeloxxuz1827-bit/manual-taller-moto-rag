# memory.md — contexto de manual-taller-moto-rag

> Última actualización: 2026-12-23. Las especificaciones viven en `docs/SPECS.md`;
> aquí se guarda el **porqué** de las decisiones y el estado del entorno.

## Decisiones técnicas (y su porqué)

| Área | Decisión | Porqué |
|---|---|---|
| LLM | AWS Bedrock, modelo por `.env` (`BEDROCK_CHAT_MODEL_ID`); default `anthropic.claude-haiku-4-5-20251001-v1:0` | Unifica con S3/EC2 en AWS (una sola factura/credencial). Elegido "configurable por .env" para poder comparar modelos sin tocar código. |
| Embeddings | `amazon.titan-embed-text-v2:0`, **1024 dimensiones** | Nativo AWS y verificado disponible en `us-east-2`. **Si cambia el modelo, hay que reindexar todo** (misma dimensión no garantiza mismo espacio vectorial). |
| Vector store V1 | ChromaDB local persistido en disco | Cero infraestructura para pruebas locales; integración directa con LangChain. |
| Vector store V2 | Supabase pgvector (fase futura) | Mismo puerto `VectorStorePort`; la migración no toca el resto del pipeline. Decidido como **fase 2, fuera de la V1**. |
| Storage | Driver local + driver S3 real (boto3); PDF de origen en `data/manual/` | Requisito: nube y local para pruebas. Bucket dedicado `manual-taller-moto-rag-610433739351` (**por crear**, requiere aprobación). |
| Extracción PDF | **Híbrida** (D-09): texto con PyMuPDF + tablas con pdfplumber, conservando nº de página | pdfplumber entrelazaba las dos columnas del manual (D-08 sigue vigente para tablas: PyMuPDF detecta 0). Ambas librerías comparten sistema de coordenadas → bboxes de tabla sin conversión. |
| Chunking | Con metadata de página/sección/fuente + IDs estables | Habilita citas en la respuesta e ingesta idempotente. Tamaño exacto: pendiente de ver el PDF real. |
| Retrieval | **MMR** (parámetros `k`, `fetch_k`, `lambda_mult` por config) | Evita resultados duplicados/solapados (p. ej. procedimiento + su tabla de torque). |
| Respuestas | En **español**, con **citas página/capítulo** | Confianza del usuario y facilidad de debugging. |
| Memoria | Historial de **N turnos por usuario** (arranque N=6, configurable) | Soporta preguntas de seguimiento ("¿y el par 2?") sin estado complejo. |
| Telegram | **Librería propia del usuario** vía `interfaces/telegram_adapter.py` | El usuario ya tiene librería para enviar/recibir mensajes y la cargará al proyecto; el núcleo RAG no depende de ningún paquete de Telegram. |
| Dependencias | pip + `requirements.txt`, `.venv` de Python 3.14 existente | Decisión explícita del usuario; venv NO se recrea. |
| Docker | `docker-compose` desde el inicio | Facilita la migración posterior a EC2. |
| Git | Init + commits por etapa, **siempre con aprobación explícita** | Regla global de trabajo. |
| Evaluación | Set de queries (`tests/evals/queries.json`) + `scripts/evaluate.py` | Detectar regresiones de retrieval tras cada cambio. |

## Infraestructura verificada (2026-10-22, solo lectura)

- **AWS**: cuenta `610433739351`, usuario IAM `vscode-dev`, región **`us-east-2`** (`sts get-caller-identity` OK).
- **Bedrock en us-east-2**: disponibles `anthropic.claude-haiku-4-5-20251001-v1:0`, `anthropic.claude-sonnet-4-6`, `amazon.nova-*-v1:0`, `amazon.titan-embed-text-v2:0`.
- **S3**: bucket del proyecto **`manual-taller-moto-rag-610433739351` creado (2026-10-22, us-east-2)**; además existen `bucket-test-entrevista` y `telegram-raw-messages-angel-...`.
- **Python**: `.venv` con 3.14.6. Compatibilidad confirmada en PyPI: `langchain` 1.4.7, `langchain-openai` 1.7.2, `chromadb` 1.5.9 (wheels abi3), `pymupdf` 2.0, `pdfplumber` 0.11.10, `boto3` 1.43.
- **Telegram**: token del bot en manos del usuario (no almacenar en memoria ni en el repo; irá a `.env`).

## Estado de fases

Ver checklist completo en `docs/SPECS.md`. **F0–F8 completadas** (F7 verificada en Telegram el 2026-12-23; F5 evaluación y F6 memoria cerradas el 2026-12-22). Pendientes de calidad: revisión del fallo q10 de evaluación y decisión D-03 (umbral de «no lo sé»). F9 (EC2) y F10 (Supabase pgvector) futuras.

## Aprendizajes

- **LangChain está en 1.x**: los ejemplos de la web en versión 0.x (`LLMChain`, cadenas clásicas) ya no aplican; usar LCEL / API 1.x y `langchain-aws` para Bedrock.
- `chromadb` publica wheels `abi3` y `onnxruntime` 1.31 tiene wheel `cp314-win_amd64` → todo instala limpio en Python 3.14.
- `list-foundation-models` de AWS CLI devuelve `modelSummaries` (no `foundationModelSummaries`).
- Con layout `src/` hace falta **instalación editable** (`pip install -e .` vía `pyproject.toml`) o `pythonpath = ["src"]` en pytest; sin eso, `import manual_taller_rag` falla.
- **Errores normalizados en el puerto**: `FileNotFoundError` tanto en local como en S3, para que la capa superior no dependa del proveedor. Ojo con `pytest.raises(match=...)`: evitar palabras con acento en el patrón si la consola no los maneja bien (falló con "raíz").
- **PyMuPDF 2.0 `find_tables` cuesta 5–8 s/página** (modelo de layout `pymupdf-layout`, sin caché): inviable en 626 páginas. **pdfplumber**: 0,05–0,2 s/página y detectó tablas en **402/626** páginas → extractor reescrito en pdfplumber (D-08).
- **Caracteres PUA de la fuente Symbol**: el manual usa U+F0D7 (`N·m`, 191 usos) y U+F046 (`→ (Página …)`, 1837 usos). Al teclearlos literalmente es inevitable confundirlos (se escribió U+F057 por U+F0D7 **dos veces**, invisible en el fuente) → **siempre `chr(0x…)` o escapes**, y verificar con `print([hex(k) for k in MAPA])`.
- La consola de Windows (cp1252) **no puede imprimir `→`** y lanza `UnicodeEncodeError` → usar `PYTHONIOENCODING=utf-8` en pytest/scripts.
- **Chroma exige IDs únicos**: bloques hermanos idénticos (fragmentos de tabla repetidos en una página) generaban hashes colisionados → el ID lleva el **ordinal del bloque** dentro de su grupo (página, tipo); determinista aunque se procese un subconjunto de páginas. Siempre test de regresión para esto.
- **pdfplumber entrelaza páginas a dos columnas**: `extract_text()` fusiona líneas base compartidas entre columnas izq/der y produce texto ilegible para RAG (p.116: «Válvula…Instalación» en la misma línea). **PyMuPDF agrupa por bloques y respeta el orden de lectura** (verificado en p.116/121/144/191) → extractor híbrido D-09 (texto PyMuPDF + tablas pdfplumber). Lección de proceso: los tests de F2 validaban *presencia* de contenido, no *orden de lectura* — añadir siempre un test de orden en PDFs multicolumna.
- **PyMuPDF usa origen arriba-izquierda** (como pdfplumber, en puntos PDF), NO el origen abajo-izquierda del estándar PDF → los bboxes de pdfplumber se pueden usar **tal cual** para filtrar palabras de PyMuPDF. Se intentó un *y-flip* innecesario que movía los bboxes a la mitad inferior de la página y anulaba la exclusión (las celdas de tabla volcaban en el texto) — detectado por el test de no-duplicación de p.130 y corregido midiendo coordenadas reales de ambas librerías lado a lado.

## Próxima acción

F7 cerrada (2026-12-23): bot conectado y respuesta real verificada en Telegram.
F0–F8 completadas y despliegue estable con GHCR + pull-deploy. Siguientes opciones:
revisar el fallo q10 de evaluación y decidir D-03 (umbral de «no lo sé»), o iniciar
F9 (EC2) / F10 (Supabase pgvector) con aprobación de recursos cloud.

## Estado 2026-12-21 — F4 + demo RAG en contenedor (bloqueado por permisos AWS)

- **Código F4 + adelanto demo** (commits `712039c`, `12b2141`, `fcbcd4d`, `810d55f` en `main`): embeddings Titan v2 (puerto + adaptador), Chroma (upsert idempotente por ID, MMR), pipeline `run_ingest`, `scripts/ingest.py`, `scripts/search.py`, retriever MMR, prompt español con citas, LLM Bedrock, `rag.py`, `interfaces/cli.py`, fábricas `get_embeddings`/`get_vectorstore`/`build_rag`. Tests herméticos: `38 passed, 5 skipped` (42 passed, 1 skipped con `RUN_PDF_TESTS=1`).
- **Despliegue (D-10)**: repo público `angeloxxuz1827-bit/manual-taller-moto-rag`; runner self-hosted `lenovo-moto` online en Lenovo (`proyectos/manual-taller-moto/actions-runner/`). Secretos AWS en GitHub Secrets (subir con scope `workflow` para push de workflows; `gh auth refresh -s workflow`).
- **Contenedor (F8 adelantada)**: `Dockerfile` (`python:3.12-slim`, usuario `appuser`, pip con `PIP_DEFAULT_TIMEOUT=120`/`PIP_RETRIES=10`) + `docker-compose.yml` (servicio `app`; volúmenes Docker `manual-taller-moto_manual_data` y `manual-taller-moto_chroma_data`). En el Lenovo sólo viven `proyectos/manual-taller-moto/{docker-compose.yml,actions-runner/}`; el PDF está dentro del volumen `manual_data` (SHA-256 verificado) y se eliminó `runtime/`. Workflows: `ci.yml` (tests + build imagen en `ubuntu-latest`), `ingest.yml` y `query.yml` (`workflow_dispatch` en `lenovo-moto`: construyen imagen, sincronizan compose y ejecutan `docker compose run` pasando credenciales desde GitHub Secrets con `-e VAR`). Imagen construida OK en Lenovo (1.25 GB); compose arrancó el contenedor.
- **Bloqueo actual (credenciales AWS incorrectas)**: las claves de `.env` y GitHub Secrets son del IAM `job-agent-bedrock` (cuenta 610433739351), que NO tiene permisos:
  - S3 bucket `manual-taller-moto-rag-610433739351`: `head_object`/`head_bucket` 403, `list_objects_v2` AccessDenied → falta `s3:ListBucket` + `s3:GetObject`/`s3:PutObject`.
  - Bedrock: `InvokeModel` denegado en `amazon.titan-embed-text-v2:0` y `anthropic.claude-haiku-4-5-20251001-v1:0` (AccessDeniedException).
  - No se escribió nada en S3 (falló en `HeadObject` antes de subir).
- **Siguiente**: usuario edita `.env` con claves de un IAM con esos permisos (p. ej. `vscode-dev` usado en F1, o ampliar política) → actualizar GitHub Secrets con `gh secret set` por stdin → relanzar `ingest.yml` (workflow_dispatch) → verificar índice en volumen → `query.yml` con pregunta real. Sin credenciales en el Lenovo ni en el repo.
- **Pendiente de seguridad (repo público)**: configurar en GitHub Settings → Actions aprobación de fork-PRs y/o Environment con revisor; el CI de PR corre en `ubuntu-latest` y los workflows self-hosted sólo se disparan con `workflow_dispatch`.

## Actualización 2026-12-21 — D-11: sin AWS (Ollama en hp)

- Decisión D-11: abandonar la dependencia de AWS para el V1: **embeddings y chat con Ollama en hp** + **storage local en volumen Docker**. El código de Bedrock/S3 se conserva como alternativa configurable (`EMBEDDINGS_PROVIDER=bedrock`/`ollama`, `LLM_PROVIDER`, `STORAGE_DRIVER`).
- hp (`yuyo-server`, Tailscale `100.98.68.66`): Ollama 0.40.21 ya escuchaba en `100.98.68.66:11434` (drop-in `20-listen.conf`) y es alcanzable desde Acer, Lenovo y contenedores. Descargado **`bge-m3`** (1.2 GB, 1024 dims, multilingüe, 8192 tokens). Chat: **`qwen2.5:3b`** ya instalado (`qwen2.5:7b` alternativa más lenta).
- **GPU de hp**: `whisper-server` ocupa ~830 MiB de VRAM → Ollama corre en **CPU** (100% CPU en `ollama ps`). `bge-m3` ~165 ms/texto (lote 64 = 10.8 s); ingesta de 2021 chunks ≈ 6 min. Subir `OLLAMA_MAX_LOADED_MODELS=2` (hoy 1 en `10-gpu-wait.conf`) evita el swap bge-m3 ↔ qwen entre embed y chat (~16-22 s por cambio); requiere sudo en hp.
- Código: `embeddings/ollama.py` (`OllamaEmbeddingsAdapter` con lotes de 64), `construir_llm_ollama` en `generation/llm.py`, Settings + fábricas en `config.py`, `langchain-ollama==1.2.0` fijado (y `ollama==0.6.5`). `docker-compose.yml` sin secretos ni AWS; workflows `ingest.yml`/`query.yml` sin secretos (construyen imagen + `docker compose run`); CI con job docker. Suite: `43 passed, 5 skipped`.
- Claves AWS de `.env`/GitHub Secrets: eran de IAM `job-agent-bedrock` sin permisos de S3 ni Bedrock de los modelos; ya no se usan. Pendiente borrar los secretos de GitHub (`gh secret delete AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY`) si se confirma.

### Resultado verificado 2026-12-21 (RAG demo funcionando sin AWS)

- **Ingesta real OK** en `ingest.yml` (run `50886545829`): 1.654 bloques → 2.021 chunks → 2.021 indexados en el volumen `chroma_data` (~22 min embeddings `bge-m3` en CPU). `subido_remoto=no`.
- **hp**: `whisper.service` (usuario) **detenido y deshabilitado** → VRAM libre 3.010 MiB. `ollama.service` reiniciado con `OLLAMA_MAX_LOADED_MODELS=2`: detecta GPU por `cuda_v12` (GTX 1050 cc 6.1; `cuda_v13` la salta). qwen2.5:3b → **18 %/82 % CPU/GPU** (~22,8 tok/s); bge-m3 con `num_gpu=0` (CPU, ~58 ms por consulta) y **ambos cargados a la vez**.
- **Ajustes de prompt/contexto** (commits `256c5d3`, `68b6fc4`, `0ed9ecf`): `_formatear_tabla` fusiona cabeceras de unidades (`Par de apriete (N·m)`…); `_sin_referencias_internas` convierte `→(Página 1C-7)` en `(ver 1C-7)`; prompt pide citar la página del fragmento. Suite: **47 passed, 5 skipped**.
- **Consulta real OK** (`query.yml` run `50895485631`, pregunta «¿Qué par de apriete lleva el sensor HO2?»): respuesta **«25 N·m, 2.5 kgf-m, o 18.5 lbf-ft. (ver página 130)»**; Fuentes: p.125, p.84, p.499, p.130, p.487, p.103. Contenedor: 13 s (embed 58 ms; prompt 7,35 s/2849 tok; generación 2,0 s/47 tok). El workflow total tarda ~55 s por checkout+build (capas cacheadas ~20 s).
- **GitHub Secrets AWS borrados** (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`); los workflows ya no reciben secretos. `.env` del Acer conserva las claves antiguas sin usar (no afecta; Settings usa `EMBEDDINGS_PROVIDER=ollama`, `LLM_PROVIDER=ollama`, `STORAGE_DRIVER=local` por defecto).
- Pendiente: formato de cita exacto `(p. N)` (ahora varía a `(ver página N)`), doble ingesta real (idempotencia cubierta por tests con Chroma en tmp), F5 evaluación, F7 Telegram.

### Ajuste de contexto para tablas gigantes (2026-12-21, commits `07c734c`)

- **Bug detectado**: con la pregunta «sensor ET», el chunk de la tabla de cableado de p.497 (9.426 chars, 36/45 filas vacías) hacía que el contexto superara los 4.096 tokens por defecto de qwen; Ollama truncaba el prompt, se perdía p.124 (donde está la respuesta) y el modelo alucinaba con «posiciones de ajedrez».
- **Arreglo**: `_formatear_tabla` descarta filas vacías y columnas sin datos (p.497: 9.426 → 2.520 chars) y `ChatOllama` usa `num_ctx` configurable (`OLLAMA_CHAT_NUM_CTX`, default **8192**; con 8192 sigue en 23 %/77 % CPU/GPU). Suite: **48 passed, 5 skipped**.
- **Verificado**: `ET` → «9.0 N·m (0.92 kgf-m, 6.65 lbf-ft) según la tabla de la página 130» (workflow `50896894425`); `HO2` directo → «25 N·m, 2.5 kgf-m, o 18.5 lbf-ft. (p. 130)»; fuera de alcance → «No encuentro esa información en el manual».
- **Formas de probar** (sin secretos ni AWS): GitHub Actions → *Consulta al manual* → Run workflow (~1 min); o directo en Lenovo: `cd ~/Documentos/Personal/angel-alfonso/proyectos/manual-taller-moto && docker compose run --rm -T app -m manual_taller_rag.interfaces.cli "pregunta"` (~13 s). Búsqueda sin LLM: `... app scripts/search.py "pregunta"`. La imagen local se reconstruye al lanzar un workflow (ingest/query).

### Bot Telegram 24/7 desplegado (2026-12-21, commit `889b603`)

- `interfaces/telegram_adapter.py` (API HTTP oficial, long polling, `/start`, `/ayuda`, `/id`; respuestas RAG + Fuentes; troceo 4000; filtro opcional `TELEGRAM_ALLOWED_CHAT_IDS`; errores sin token).
- `docker-compose.yml`: servicio `bot` con `restart: unless-stopped` + volumen `chroma_data`; token por entorno (`${TELEGRAM_BOT_TOKEN:-}`).
- Workflow `deploy.yml` (`workflow_dispatch` en `lenovo-moto`): sincroniza compose, construye imagen y `docker compose up -d --no-deps --force-recreate bot`.
- Secreto `TELEGRAM_BOT_TOKEN` subido a GitHub Secrets desde `.env` por stdin. Despliegue OK (`50898440246`): `manual-taller-moto-bot-1` **Up**, `restart=unless-stopped`, log «Bot conectado: @Rag_Moto_Agent_Bot». Suite: `56 passed, 5 skipped`.
- Pendiente: confirmar respuesta real en Telegram; restringir chat (usar `/id` y secreto `TELEGRAM_ALLOWED_CHAT_IDS`); memoria F6; actualizar SPECS F7 a ✅ tras prueba.

### Ajuste de calidad RAG (2026-12-21, commits `4d2fde4`, `78c566d`)

- **Problema**: qwen2.5:3b daba respuestas sin sentido (bujía → palanca de cambios; ABS → no encontrado) por MMR λ=0.5 (colaba fragmentos ajenos) y poca fidelidad del 3B al contexto.
- **Cambios**: `MMR_LAMBDA_MULT=0.85` (relevancia) y `RETRIEVAL_K=4`; chat por defecto **`llama3.2:3b`** (ya en hp, ~71 % GPU con bge-m3 en CPU, respuestas 4–15 s en caliente; primera tras inactividad ~30–40 s por carga). Prompt: ignorar fragmentos ajenos. `TELEGRAM_ALLOWED_CHAT_IDS=2128160911` en GitHub Secrets (solo el chat del dueño).
- **Verificado directo**: bujía → pasos correctos (p.226/230/229); llanta trasera → pasos resumidos (p.294); ABS → «Sí, la GSX250F tiene frenos ABS»; ET → 9,0 N·m; perno cubierta → 5.5/0.56/4.05; ISC → 5.0/0.51/3.70. Suite 57 passed, 5 skipped. Bot redesplegado (`deploy.yml`).

### Retrieval híbrido (2026-12-21, D-13)

- Tras el banco de 17 preguntas: 15/17 correctas; fallos #13 (ajuste de cadena: prompt mezclaba inspección de longitud con ajuste) y #15 (DTC C13: la búsqueda vectorial no traía p.74).
- `retrieval/bm25.py`: BM25 en Python puro (tokenizador sin acentos + stopwords, conserva códigos). `vectorstore/chroma.py`: `mmr_search` híbrido = densa (Chroma `query`) + BM25 → **RRF** → **MMR** con relevancia RRF normalizada y embeddings ya guardados (no re-embebe); `HYBRID_SEARCH=false` vuelve al MMR vectorial. Cache BM25 se invalida en `add_documents`/`delete_all`.
- `generation/prompts.py`: regla de subsecciones (si hay «Inspección…» y «Ajuste…», usar solo la que corresponde a la pregunta).
- Tests: `tests/test_bm25.py` + casos híbridos en `tests/test_vectorstore.py`; suite **66 passed, 5 skipped**.

### Verificación híbrido + orden de contexto (2026-12-21, commit `9e44118`)

- `construir_contexto` ordena por `(page, chunk_index)`: en #13 los pasos 1-2 están al final de p.308 y 3-6 al inicio de p.309; en orden de manual llama3.2:3b los une y ya no mezcla la inspección de longitud.
- Verificado directo: #13 → pasos correctos 1-6 (p.309/308/36); #15 → ahora incluye p.74 y cita DTC P0105/P0107 (C13), circuito del sensor IAP (redacción algo imprecisa: dice «sensor de inyección de aire»); HO2 sigue correcto (25/2.5/18.5). Suite **66 passed, 5 skipped**; deploy `50911320038` OK.
- `HYBRID_SEARCH=false` en compose/.env revierte a dense+MMR si hiciera falta.

### Flujo de ramas + entorno local + F5/F6 (2026-12-22)

- **Flujo tipo job-agent**: ramas `feature/<tema>` y `fix/<tema>` → PR a `dev` → PR `dev` → `main`.
  Solo un push a `main` dispara `deploy.yml` (guard: `git diff --quiet $GITHUB_SHA origin/dev`,
  fail-closed). CI en `main`, `dev`, `feature/**`, `fix/**` y PRs. `make hooks` instala
  `scripts/pre-push-guard.sh` (bloquea push a `main` con commits fuera de `dev`).
  Añadidos `CONTRIBUTING.md`, `Makefile`, `docs/dev-local.md`, `scripts/sync_index.sh`.
- **Entorno local (Acer)**: `.env` local actualizado (Ollama hp, `HYBRID_SEARCH=true`,
  `RETRIEVAL_K=4`, `MMR_LAMBDA_MULT=0.85`); índice `.chroma/` copiado del volumen Docker del
  Lenovo con `make local-sync-index` (28 MB, solo lectura en el servidor); `make local-search`,
  `make local-ask`, `make local-cli`, `make local-eval`. No hace falta desplegar para probar.
- **F5 evaluación**: `tests/evals/queries.json` (22 casos: 20 evaluables + 2 fuera de alcance),
  `src/manual_taller_rag/evaluation.py` + `scripts/evaluate.py` (`hit@k`/`recall@k`, `--json`,
  `--min-hit`), `build_retriever` en config. Baseline local k=4 híbrido: **hit@4 95,0 % (19/20)**,
  **recall@4 84,2 %**; fallo q10 «¿Cómo se retira e instala la rueda trasera?» recupera p.408/298/409
  (sensor ABS / cojinete) en vez de p.294/295 (título del manual «rueda trasero»). D-05: umbral
  de regresión `hit@4 >= 0,90` en `make local-eval`.
- **F6 memoria**: `chat_history.py` (`HistorialConversacion`, `Turno`, `MEMORY_MAX_TURNS=6`,
  aislado por usuario, hilos); `rag.answer(pregunta, usuario_id=...)` expande la consulta de
  retrieval si es seguimiento (`consulta_recuperacion`) y manda historial al prompt; CLI usa
  `usuario_id="cli"` + comando `limpiar`; Telegram usa `chat_id` + `/limpiar` (`/nuevo`).
  Verificado local real: «¿par del sensor HO2?» → 25 N·m; «¿y el sensor ET?» → 9,0 N·m (p.124/125).
- Suite: **96 passed, 5 skipped**. Commits en `dev`: `9aca1b1`, `89ee0a5`, `a628719`, `f063cce`
  (ramas `feature/...` fusionadas y borradas en local; `dev` publicada en `origin/dev`;
  `main` sigue en `039ff3b`, sin release todavía).

### Respaldo en dos copias (2026-12-22)

- **Guía**: `hp:/mnt/respaldos/README.md` (reglas: dos copias, autocontenido con `source/`,
  sin secretos, permisos `yuyo:respaldo 770/660`, horario 03:00/03:30/04:00 Bogotá,
  retención job-agent 7 días). Proyecto añadido al inventario y a las rutas canónicas
  del README del disco.
- **Lenovo** `~/.local/bin/manual-taller-moto-backup.sh` + timer usuario
  `manual-taller-moto-backup.timer` (03:30 Bogotá, `Persistent=true`, `enabled`):
  comprueba/despierta hp (`hp wake`), `flock`, copia Chroma en caliente (API sqlite
  backup + segmentos) → `chroma_<stamp>.tar.gz`, empaqueta volumen `manual_data` (PDF) →
  `manual_<stamp>.tar.gz`, `checksums_<stamp>.txt`, retención 7 días, snapshot `source/`
  del checkout del runner (main desplegado; `COMMIT.txt` = `9e44118…`) y `docker-compose.yml`;
  `rsync` a hp con `--delete` en `backups/` y `source/`; chgrp/chmod `respaldo`/770/660 y
  `sha256sum -c` remoto.
- **hp** `~/.local/bin/backup-disk.sh` (backup `.bak.2026-12-23_040716`) añade bloque
  `manual-taller-moto`: espeja con `--delete` desde hp a
  `/mnt/respaldos/angel-lenovo-debian/manual-taller-moto/` (vía `sg respaldo`).
  `backup-disk.service` ejecutado OK (sincronizó Immich, job-agent y manual-taller-moto).
- **Copias**: hp `/home/yuyo/Documentos/Personal/angel-alfonso/manual-taller-moto/` y disco
  `/mnt/respaldos/angel-lenovo-debian/manual-taller-moto/` con `{backups,source,docker-compose.yml}`.
  Dos juegos iniciales (`20261222_230720` manual y `20261222_231025` vía systemd).
- **Verificación**: checksums OK en hp y disco; `gzip -t` OK; restauración de Chroma en
  temp (Acer) → `PRAGMA integrity_check=ok`, 2.021 chunks, búsqueda funcional; SHA-256 PDF
  restaurado `2ebfc237…` idéntico al volumen; source 61 archivos sin `.env`/`.git`/`data`/
  `.chroma`; permisos 770/660 `yuyo:respaldo`.
- **Harness global**: `~/Sistema/AGENTS.md` (sección `## Respaldos (/backup)`) y
  `~/.config/opencode/commands/backup.md` actualizados con `manual-taller-moto` (paso 3.b,
  verificaciones, timers) y regla de mantenimiento: al añadir/modificar algo del respaldo
  actualizar **ambos** archivos + inventario del README del disco.

### Despliegue seguro sin runner (2026-12-23)

- **Sin runners self-hosted**: se eliminaron los runners de GitHub (units deshabilitadas,
  carpetas borradas y desregistrados en GitHub) tras la auditoría de seguridad.
- **GHCR + pull-deploy**: `publish.yml` (push a `main`, runner `ubuntu-latest`) construye y
  publica `ghcr.io/angeloxxuz1827-bit/manual-taller-moto-rag:latest` y `:sha-<commit>`.
  En Lenovo, `scripts/deploy-pull.sh` descarga y recrea solo `bot` si cambia la imagen.
- **Workflows eliminados**: `deploy.yml`, `ingest.yml` y `query.yml` (dependían de self-hosted).
  Ingesta/consulta ahora se ejecutan manualmente en Lenovo con `docker compose run`.
- **Secretos**: `TELEGRAM_BOT_TOKEN`/`TELEGRAM_ALLOWED_CHAT_IDS` viven solo en `.env` local `600`
  del Lenovo; no se usan GitHub Secrets para desplegar.

### Cierre F7 — respuesta real en Telegram (2026-12-23)

- Mensaje real del usuario al bot `@Rag_Moto_Agent_Bot`: «¿Qué par de apriete lleva el sensor HO2?».
- Respuesta recibida: «25 N·m (2.5 kgf-m, 18.5 lbf-ft)» con fuentes p.126/125/72.
- Logs del contenedor `manual-taller-moto-bot-1`: mensaje recibido 15:19:25, embeddings/chat
  contra Ollama en hp con HTTP 200 y respuesta enviada 15:20:07 (42,1 s).
- Fase 7 marcada ✅ en `docs/SPECS.md`; quedan pendientes calidad q10/D-03 y fases futuras F9/F10.
