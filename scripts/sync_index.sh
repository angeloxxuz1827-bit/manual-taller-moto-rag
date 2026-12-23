#!/usr/bin/env bash
# Copia el índice Chroma del contenedor del Lenovo al .chroma/ local del Acer.
#
# Uso (para probar cambios sin desplegar):
#   make local-sync-index
#   ./scripts/sync_index.sh
#
# Variables opcionales:
#   REMOTE=lenovo                             alias SSH del servidor
#   VOLUME=manual-taller-moto_chroma_data     volumen Docker del índice
#   IMAGE=python:3.12-slim                    imagen usada solo para empaquetar
#
# No toca el índice remoto (lo monta :ro) ni el despliegue del Lenovo.
set -euo pipefail

REMOTE="${REMOTE:-lenovo}"
VOLUME="${VOLUME:-manual-taller-moto_chroma_data}"
IMAGE="${IMAGE:-python:3.12-slim}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/.chroma"
TMP="$(mktemp -d "${DEST}.sync.XXXXXX")"

limpiar() {
  rm -rf "$TMP"
}
trap limpiar EXIT

echo "Descargando índice $VOLUME desde $REMOTE…"
ssh "$REMOTE" "docker run --rm -v ${VOLUME}:/data:ro ${IMAGE} tar czf - -C /data ." \
  | tar xzf - -C "$TMP"

if [ ! -f "$TMP/chroma.sqlite3" ]; then
  echo "ERROR: el índice descargado no contiene chroma.sqlite3." >&2
  exit 1
fi

# Reemplazo limpio: si queda un archivo viejo en .chroma/ Chroma puede leer mal.
rm -rf "$DEST"
mv "$TMP" "$DEST"
trap - EXIT

echo "Índice local listo en $DEST"
