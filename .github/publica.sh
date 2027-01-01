#!/usr/bin/env bash
# Guarda archivos generados en main. Uso: bash .github/publica.sh "mensaje" archivo...
# Un `git add` por archivo: con uno solo para todos, si falta UNO git no añade NINGUNO y el commit
# sale "sin cambios" en verde. Así se perdieron seis meses de registros de KONCORDE.
set -u
mensaje="$1"; shift
git config user.name  "github-actions[bot]"
git config user.email "github-actions[bot]@users.noreply.github.com"
for f in "$@"; do
  if [ -e "$f" ]; then git add -- "$f" || exit 1; else echo "aviso: $f no existe todavía"; fi
done
if git diff --cached --quiet; then echo "Sin cambios que publicar"; exit 0; fi
git commit -q -m "$mensaje" || exit 1
git --no-pager show --stat --format='%s' HEAD
for i in 1 2 3 4 5; do
  git push -q origin HEAD:main && { echo "Publicado"; exit 0; }
  echo "Otro flujo publicó antes; reintento $i"
  sleep $((i * 5))
  git fetch -q origin main && git merge -q -X ours --no-edit origin/main || git merge --abort 2>/dev/null
done
echo "No se pudo publicar tras varios intentos"; exit 1
