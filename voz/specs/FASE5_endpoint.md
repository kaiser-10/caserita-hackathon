# Spec Fase 5 — Endpoint FastAPI + página de prueba (+ ASR mínimo)

Python `.venv/bin/python`. NO modificar `app/tools.py`, `app/agent.py`, `app/prompt.py`, `app/llm.py`, `app/search.py`.
NUNCA mostrar el contenido de `apikey.env` / `.env`.

Puerto por defecto **8008** (la web del compañero usa 8000 con `python3 -m http.server`).

## 1. `app/asr.py` (versión mínima; la Fase 4 la afinará)
```python
ASR_MODEL = os.environ.get("ASR_MODEL", "small")   # CPU: small int8
def get_modelo() -> WhisperModel  # lazy singleton, device="cpu", compute_type="int8", cpu_threads=os.cpu_count()
def initial_prompt() -> str       # "Pedido de verdulería en Chile: " + sinónimos de catalogo.json (primer sinónimo + nombre de cada producto, sin repetir) + claves del glosario; recortar a ~600 caracteres
def transcribir(audio: bytes, sufijo: str = ".webm") -> dict  # {"texto": str, "ms": int, "idioma": str}
```
- Escribir el audio a un archivo temporal (faster-whisper decodifica webm/ogg/wav con PyAV) y llamar
  `model.transcribe(path, language="es", vad_filter=True, vad_parameters={"min_silence_duration_ms": 1500}, initial_prompt=initial_prompt(), beam_size=1)`.
- Unir segmentos, `strip()`. Borrar el temporal.

## 2. `app/main.py` (FastAPI)
- `app = FastAPI(title="Caserita voz")`, CORS abierto (`allow_origins=["*"]`, métodos y headers `*`).
- Al arrancar (`lifespan` o evento startup): precargar `get_buscador()` (para que el primer turno no tarde) y llamar `llm.cargar_env()`. El ASR NO se precarga (solo al primer `/voice/turn`), salvo `PRELOAD_ASR=1`.
- Montar `static/` en `/static` y `GET /` → redirige a `/static/test.html`.
- `GET /health` → `{"ok": true, "proveedores": [nombres de llm._proveedores() SIN keys], "asr_cargado": bool}`.

### `POST /text/turn`
Body JSON:
```json
{"session_id": "abc", "texto": "quiero 2 kilos de papas", "carro": [{"id":"papa","cantidad":1,"nota":null}]}
```
`carro` opcional (si viene, es la fuente de verdad: se pasa a `agent.turno(..., carro_web=carro)`).
Respuesta 200:
```json
{"transcripcion": "<texto>", "respuesta_texto": "...", "acciones": [...], "productos_mostrar": [...],
 "carro": {"items": [...], "total": 0}, "esperando": null, "ms": {"asr": 0, "agente": 1234, "total": 1240}}
```
(`debug` del agente se incluye solo si query `?debug=1`.)

### `POST /voice/turn`
multipart: `audio` (archivo), `session_id` (str), `carro` (str JSON opcional). → `asr.transcribir` → si texto vacío responder 200 con
`respuesta_texto="No le escuché bien. ¿Me lo puede repetir?"`, `acciones=[]`, `esperando` = el anterior (o null) → si no, mismo flujo que texto. `ms.asr` con el tiempo de ASR.

### `POST /reset` body `{"session_id"}` → `agent.reset`. `{"ok": true}`.

### Errores y tiempos
- Ejecutar `agent.turno` en threadpool (`run_in_threadpool` / `asyncio.to_thread`) con `asyncio.wait_for(..., timeout=TURNO_TIMEOUT_S)` (env, default 15). Timeout → **504** `{"error":"timeout"}`.
- `llm.LLMError` → **503** `{"error":"llm_no_disponible"}`. Otra excepción → 500 `{"error":"interno"}` (log del traceback en servidor, sin keys).
- Validación: `texto` vacío → 400. Lock por `session_id` (asyncio.Lock en dict) para que dos turnos de la misma sesión no se pisen.
- Log por turno en una línea: session, ms, tool_calls (nombres), proveedor.

### Arranque
`scripts/run.sh`: `cd` raíz; `exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8008}`.

## 3. `static/test.html`
Una sola página, sin dependencias externas. Fuente grande (≥ 22px base), alto contraste, apta para personas mayores.
- Botón grande redondo **"Mantener para hablar"** (pointerdown → empezar MediaRecorder; pointerup/pointerleave → parar y enviar a `/voice/turn` como `audio` con nombre `turno.webm`). También barra espaciadora (keydown/keyup).
- Campo de texto + botón "Enviar" → `/text/turn` (plan B).
- Muestra: transcripción ("Usted dijo: …"), respuesta ("Caserita: …"), lista de productos_mostrar (nombre + precio formateado `$1.290` + unidad + "sin stock" si aplica), carro (ítems con cantidad, subtotal y total), indicador `esperando`, y tiempos `ms`.
- Mantiene su propio carro a partir de `respuesta.carro` y lo envía como `carro` en cada turno (igual que hará la web).
- Lee la respuesta con `speechSynthesis` usando voz `es-CL` si existe, si no cualquier `es-*`; `rate = 0.95`.
- `session_id` aleatorio guardado en `sessionStorage` (try/catch). Botón "Reiniciar" → `/reset` y limpia la vista.
- URL base: `location.origin` (se sirve desde el mismo FastAPI).

## 4. `tests/test_api.py`
Con `fastapi.testclient.TestClient`, **mockeando `app.agent.turno`** (monkeypatch) para no gastar cuota:
- `/health` 200; `/text/turn` 200 con todas las claves del contrato; pasa `carro` a `turno`; texto vacío 400; `LLMError` → 503; turno lento (mock que duerme, con `TURNO_TIMEOUT_S` chico) → 504; `/reset` 200.
- `/voice/turn` con `asr.transcribir` mockeado: flujo OK y texto vacío.

## Criterio de aceptación
- `pytest tests/` verde (sin llamadas reales al LLM).
- `scripts/run.sh` levanta; `curl -s localhost:8008/health` OK; UNA llamada real a `/text/turn` ("un kilo de papas") responde con acción agregar.
