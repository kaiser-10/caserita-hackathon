#!/usr/bin/env bash
# Prueba real de punta a punta: levanta el servicio, hace 2 turnos de texto (Gemini) y 1 de voz (Whisper), y lo apaga.
# Uso: scripts/prueba_integracion.sh [ruta.wav]
set -u
cd "$(dirname "$0")/.." || exit 1
PORT=${PORT:-8008}
URL="http://localhost:$PORT"
WAV=${1:-}
SID="prueba-$RANDOM"

PORT=$PORT scripts/run.sh > data/cache/servidor_prueba.log 2>&1 &
PID=$!
trap 'kill $PID 2>/dev/null; wait $PID 2>/dev/null' EXIT

echo "Esperando que el servicio levante..."
for _ in $(seq 1 60); do curl -sf "$URL/health" >/dev/null && break; sleep 1; done
echo "== /health"; curl -s "$URL/health"; echo

turno() {
  echo "== cliente: $1"
  curl -s -X POST "$URL/text/turn" -H 'Content-Type: application/json' \
    -d "{\"session_id\":\"$SID\",\"texto\":\"$1\",\"carro\":$2}" |
    python3 -c 'import json,sys; r=json.load(sys.stdin); print("caserita:", r.get("respuesta_texto")); print("acciones:", r.get("acciones")); print("esperando:", r.get("esperando"), "| carro total:", (r.get("carro") or {}).get("total"), "| ms:", r.get("ms")) if "error" not in r else print("ERROR", r)'
}
turno "quiero 3 paltitas maduritas pa hoy" "[]"
turno "sí" "[]"

if [ -n "$WAV" ] && [ -f "$WAV" ]; then
  echo "== /voice/turn con $WAV (la primera vez descarga/carga Whisper small)"
  curl -s -X POST "$URL/voice/turn" -F "audio=@$WAV" -F "session_id=$SID-voz" |
    python3 -c 'import json,sys; r=json.load(sys.stdin); print("transcripción:", r.get("transcripcion")); print("caserita:", r.get("respuesta_texto")); print("ms:", r.get("ms"))'
fi
echo "== listo (log del servidor en data/cache/servidor_prueba.log)"
