# Imagen del RAG del manual de taller (V1: Chroma embebido en el contenedor).
# Construida en el runner del Lenovo o en CI; los datos viven en volúmenes
# Docker (ver docker-compose.yml), no en el host.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10 \
    ANONYMIZED_TELEMETRY=FALSE

WORKDIR /app

# Capa de dependencias (se reutiliza mientras requirements.txt no cambie)
RUN pip install "setuptools>=68" wheel
COPY requirements.txt ./
RUN pip install -r requirements.txt

# Código y paquete editable
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-build-isolation --no-deps -e .

COPY scripts ./scripts

# Usuario sin privilegios y directorios de datos dentro de los volúmenes
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /runtime/data /runtime/.chroma \
    && chown -R appuser:appuser /runtime

USER appuser

ENTRYPOINT ["python"]
CMD ["-m", "manual_taller_rag.interfaces.cli"]
