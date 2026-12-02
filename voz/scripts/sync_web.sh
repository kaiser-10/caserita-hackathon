#!/usr/bin/env bash
# Copia los archivos versionados de este proyecto a ../caserita-web/voz (repo de la web, rama voz-backend).
set -euo pipefail
cd "$(dirname "$0")/.."
DEST=../caserita-web/voz
mkdir -p "$DEST"
git ls-files -z | rsync -a --from0 --files-from=- --delete-missing-args ./ "$DEST/"
echo "Sincronizado en $DEST"
