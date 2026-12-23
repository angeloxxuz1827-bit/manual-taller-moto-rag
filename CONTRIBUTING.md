# Flujo obligatorio: ramas + Pull Requests

Mismo flujo que el proyecto `job-agent`:

```text
feature/<nombre> ──┐
                   ├──► dev ──► main ──► Publicar imagen (GHCR) ──► pull-deploy Lenovo
fix/<nombre> ──────┘
```

Reglas duras:

- **NUNCA** hagas push directo a `main` ni a `dev`. Todo entra por PR contra `dev`.
- **NUNCA** mezcles una rama de trabajo directamente en `main`: `main` solo recibe
  `dev`, porque `publish.yml` publica la imagen en push a `main` y exige que el
  contenido venga de `dev`.
- **Probar en local siempre** antes de pensar en desplegar. El despliegue no es la
  forma de probar: usa el entorno de [`docs/dev-local.md`](docs/dev-local.md).
- **No desplegar sin autorización explícita**: un push a `main` publica una imagen
  nueva y el Lenovo la aplicará en el siguiente pull-deploy.

## Por cada tarea

1. Parte de `dev` actualizado:
   ```bash
   git switch dev && git pull --ff-only
   git switch -c feature/<tema-corto>      # o fix/<tema-corto>
   ```
2. Implementa. Verifica antes de subir:
   ```bash
   make test
   ```
   Y si el cambio toca retrieval/generación, pruébalo contra el índice local
   (`make local-eval`, `make local-ask Q="…"`).
3. Commits convencionales y atómicos:
   ```text
   fix(<scope>): <qué se arregla>
   feat(<scope>): <qué se añade>
   chore: <mantenimiento>
   ```
4. Sube la rama:
   ```bash
   git push -u origin HEAD
   ```
5. Abre el PR contra `dev` (no contra `main`):
   ```bash
   gh pr create --base dev --head "$(git branch --show-current)" \
     --title "<el título del commit principal>" --body-file - <<'BODY'
   ## Qué cambia
   ...
   ## Por qué
   ...
   ## Cómo se probó
   make test (X tests), prueba local: ...
   ## Riesgo / reversión
   ...
   BODY
   ```
6. Espera el CI:
   ```bash
   gh pr checks --watch
   ```
   Si falla, arregla en la **misma rama** y `git push` (el PR se actualiza solo).
7. Merge solo con CI en verde:
   ```bash
   gh pr merge --squash --delete-branch
   ```
8. Publicar a producción cuando `dev` esté estable y probado (con el "sí" del
   usuario):
   ```bash
   gh pr create --base main --head dev --title "release: <resumen>"
   # merge → publish.yml publica la imagen → Lenovo pull-deploy
   ```

## Guard de `publish.yml`

`Publicar imagen` compara el **contenido** de `main` con `origin/dev`:

```bash
git diff --quiet "$GITHUB_SHA" refs/remotes/origin/dev
```

Un PR squash/merge de `dev` a `main` pasa si el árbol coincide; si `main` tiene
cambios que no están en `dev`, aborta sin desplegar.

## Guard local de pre-push

`make hooks` (una vez por clon) instala `scripts/pre-push-guard.sh`, que bloquea
cualquier push a `main` cuyo commit no esté ya en `dev`. Escape puntual y
consciente: `ALLOW_MAIN_PUSH=1 git push origin main` (sigue sujeto al guard del
workflow).

## Límites

- Un PR = una tarea. No mezcles refactors ni formato con el arreglo.
- Sin secretos en el cuerpo ni en los commits.
- No borres `dev` ni `main`.
