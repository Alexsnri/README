#!/usr/bin/env bash
# Guarda el estado en la rama apertura-state (un solo commit que se reemplaza). Lo llama apertura.py.
set -euo pipefail
cd "$STATE_DIR"
[ -f state.json ]
rm -rf .git
git init --quiet -b apertura-state
git config user.name "apertura-bot"
git config user.email "apertura-bot@users.noreply.github.com"
git add -A
git commit --quiet -m "Apertura: estado $(date -u +'%F %H:%M')"
git push --quiet --force "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}" apertura-state
