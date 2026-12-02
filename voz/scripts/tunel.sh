#!/usr/bin/env bash
# Expone el servicio local (:8008) con una URL https pública temporal (Cloudflare quick tunnel, gratis, sin cuenta)
# y muestra el link de la página publicada ya conectada. Ctrl+C cierra el túnel.
set -u
PORT=${PORT:-8008}
PAGINA="https://kaiser-10.github.io/caserita-hackathon/caserita.html"
BIN=$(command -v cloudflared || echo "$HOME/.local/bin/cloudflared")
if [ ! -x "$BIN" ]; then
  echo "Falta cloudflared. Instalar (una vez):"
  echo "  curl -L -o ~/.local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x ~/.local/bin/cloudflared"
  exit 1
fi
curl -sf "http://localhost:$PORT/health" >/dev/null || { echo "Primero levante el servicio: scripts/run.sh"; exit 1; }
LOG=$(mktemp)
"$BIN" tunnel --no-autoupdate --url "http://localhost:$PORT" >"$LOG" 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null; rm -f "$LOG"' EXIT
for _ in $(seq 1 30); do
  URL=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG" | head -1)
  [ -n "$URL" ] && break; sleep 1
done
if [ -z "${URL:-}" ]; then echo "No se obtuvo la URL del túnel:"; cat "$LOG"; exit 1; fi
echo
echo "Servicio público: $URL"
echo "Página conectada (abrir en cualquier dispositivo, Chrome):"
echo "  $PAGINA?api=$URL"
echo "(Queda guardado en ese navegador; para volver al modo demo: $PAGINA?api=no)"
echo "Ctrl+C para cerrar el túnel."
wait $PID
