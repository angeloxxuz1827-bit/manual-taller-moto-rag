#!/usr/bin/env bash
# Despliegue en Lenovo: descarga la imagen publicada en GHCR y recrea el bot
# solo si cambió el digest o si el bot no está corriendo.
# Uso: scripts/deploy-pull.sh
set -euo pipefail

DEPLOY_DIR="${DEPLOY_DIR:-$HOME/Documentos/Personal/angel-alfonso/proyectos/manual-taller-moto}"
IMAGE="ghcr.io/angeloxxuz1827-bit/manual-taller-moto-rag:latest"

cd "$DEPLOY_DIR"

if [ ! -f .env ]; then
  echo "ERROR: falta $DEPLOY_DIR/.env (TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_CHAT_IDS)." >&2
  exit 1
fi
chmod 600 .env

compose=(docker compose --env-file .env)

before=$(docker image inspect --format '{{.Id}}' "$IMAGE" 2>/dev/null || true)
echo "Descargando $IMAGE"
"${compose[@]}" pull --quiet
after=$(docker image inspect --format '{{.Id}}' "$IMAGE" 2>/dev/null || true)
[ -n "$after" ] || { echo "ERROR: no se pudo descargar $IMAGE (¿docker login ghcr.io?)" >&2; exit 1; }

bot_running=$("${compose[@]}" ps --status running --services 2>/dev/null | grep -cx bot || true)
if [ -n "$before" ] && [ "$before" = "$after" ] && [ "$bot_running" = "1" ]; then
  echo "manual-taller-moto ya está actualizado ($after)"
  exit 0
fi

echo "Actualizando manual-taller-moto: ${before:-ninguna} -> $after"
"${compose[@]}" up -d --no-deps --force-recreate bot
"${compose[@]}" ps
