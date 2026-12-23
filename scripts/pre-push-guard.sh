#!/usr/bin/env bash
# Guard de pre-push: no se empuja a main nada que no esté en dev.
#
# Flujo: se trabaja en dev -> se prueba -> se fusiona dev en main -> push.
# Escape puntual y consciente: ALLOW_MAIN_PUSH=1 git push origin main
#
# Instalación (una vez por clon): make hooks
set -euo pipefail

PROTECTED_REF="refs/heads/main"
ZERO_SHA="0000000000000000000000000000000000000000"

if [ "${ALLOW_MAIN_PUSH:-0}" = "1" ]; then
  echo "pre-push: ALLOW_MAIN_PUSH=1; se permite el push a main." >&2
  exit 0
fi

# Referencia de dev lo más fresca posible; si no hay red, se usa la local.
git fetch --quiet --no-tags origin dev 2>/dev/null || true

dev_ref=""
for candidate in refs/remotes/origin/dev refs/heads/dev; do
  if git rev-parse --verify --quiet "$candidate" >/dev/null; then
    dev_ref="$candidate"
    break
  fi
done

status=0
while read -r _local_ref local_sha remote_ref _remote_sha; do
  [ "$remote_ref" = "$PROTECTED_REF" ] || continue

  if [ "$local_sha" = "$ZERO_SHA" ]; then
    echo "pre-push: borrar main no está permitido desde aquí." >&2
    status=1
    continue
  fi

  if [ -z "$dev_ref" ]; then
    echo "pre-push: no existe dev (ni local ni origin/dev)." >&2
    echo "          Crea dev y trabaja allí antes de tocar main." >&2
    status=1
    continue
  fi

  if git merge-base --is-ancestor "$local_sha" "$dev_ref" 2>/dev/null; then
    continue
  fi

  echo "pre-push: el commit $local_sha no está en $dev_ref." >&2
  echo "          main solo recibe lo que ya pasó por dev." >&2
  echo "          Pendiente de fusionar:" >&2
  git log --oneline "$dev_ref..$local_sha" 2>/dev/null | sed 's/^/            /' >&2 || true
  echo "          Flujo correcto:" >&2
  echo "            git switch main && git merge --ff-only dev && git push origin main" >&2
  status=1
done || true

exit "$status"
