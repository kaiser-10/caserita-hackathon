# PROGRESO — Caserita (servicio de voz)

## Fase 0 — Setup ✅
- Hardware: sin GPU NVIDIA (Intel UHD integrada), 8 núcleos, 15 GB RAM. Docker disponible.
- Python: venv `.venv` con **Python 3.11** (el sistema trae 3.14; se evita por compatibilidad de wheels de torch/ctranslate2). torch CPU.
- **Decisión:** búsqueda vectorial en memoria con numpy (39 productos; Qdrant no aporta y agrega un contenedor al demo).
- **Decisión ASR (pendiente de medir en Fase 4):** sin GPU → faster-whisper `small`/`medium` en `int8` CPU.
- Estructura: `app/`, `scripts/`, `tests/`, `static/`, `specs/` (especificaciones para delegar), `requirements.txt`, `.env.example`, `.gitignore`.
- **Bloqueo:** falta `.env` con `GEMINI_API_KEY` / `GROQ_API_KEY` (necesario desde Fase 3).

## Fase 1 — Embeddings y búsqueda ✅
- Spec: `specs/FASE1_busqueda.md`.
- `data/eval_busqueda.json`: 89 casos (diminutivos, glosario, ASR, trampas, sin stock, cantidades, 8 aclaraciones); cubre los 39 ids.
- **Métricas (e5-base, pesos por defecto W_SEM=0.5, W_FUZZ=0.3, BONUS=0.3):** Hit@1 98,8 % (80/81), Hit@3 98,8 %, aclaraciones 8/8, 0 espurias, ~104 ms/consulta CPU.
- Sinónimo `"ayuya"` → hallulla **aprobado y agregado** → Hit@1 = Hit@3 = **100 %** (81/81).

## Fase 2 — Herramientas (adelantada en paralelo; no depende de los pesos de búsqueda)
- Spec: `specs/FASE2_tools.md`. `app/tools.py` + `tests/test_tools.py`: **91/91 tests OK**.
- Decisión: `confirmar_pedido` sin resumen devuelve el resumen + acción `ver_carro` (el frontend muestra el carro mientras se lee).
- Decisión: `lo_de_siempre` y `agregar_receta` son de 2 pasos (`agregar=false` propone, `agregar=true` tras el "sí").
- Pendiente Fase 5: SIN_STOCK sin sustituto → `esperando=null`.
- **Integración con la web** (`kaiser-10/caserita-hackathon`, clonada en `../caserita-web`): la web usa ASR de Chrome y tiene el enchufe `cerebroIA(texto, estado)` → `{decir, acciones}`.
  - Decisión: acción `agregar` lleva la cantidad TOTAL (la web fija, no suma); quita parcial → `{"tipo":"cantidad"}`. Tests actualizados (91/91).
  - Decisión: el carro de la web es la fuente de verdad → el endpoint recibirá `carro` en cada turno y sincronizará la sesión.

## Fase 3 — Agente ✅
- Keys en `apikey.env` (ignorado por git con `*.env`). Formato: línea suelta = GEMINI_API_KEY. No hay key de Groq aún.
- **Modelo Gemini (verificado listando la API):** `gemini-2.5-flash` ya no está disponible para cuentas nuevas (404); `gemini-3.x-flash` daban 503 (alta demanda).
  **Elegido `gemini-3.5-flash-lite`** (0,8 s, tool calling OK); respaldo `gemini-3.1-flash-lite`, luego Groq si hay key.
- System prompt escrito por el orquestador en `app/prompt.py` (~5.900 caracteres, incluye catálogo, reglas, glosario).
- Nuevas herramientas: `alerta_fraude` (acción `alerta_fraude` que la web ya maneja) y `sincronizar_carro` (carro de la web = fuente de verdad). 94 tests OK.
- Spec: `specs/FASE3_agente.md`. `app/llm.py`, `app/agent.py`, `scripts/agente_cli.py`, `scripts/eval_agente.py`.
- **Eval agente (15 conversaciones, 35 turnos):** corrida 1: 12/15 → arreglos → **corrida final: 15/15**. Latencia media 2,6 s, p95 4,9 s. 67 llamadas LLM (51 flash-lite 3.5, 16 failover a 3.1 por 503).
- Fallos de la corrida 1 y arreglos:
  - Varios productos en una frase → agregaba solo uno. Prompt regla 7b.
  - "un litro de leche" → preguntaba entera/sin lactosa. Regla 7 restringida a pan/queso/palabras desconocidas.
  - Fraude: decía "avisé a su hija" sin llamar la herramienta. **Guardia en código** en `agent.py` (regex de señales de estafa → fuerza `alerta_fraude`) + prompt reforzado.
- **Validación en código añadida a tools:** `confirmado=true` / `agregar=true` solo valen si hay una propuesta pendiente de ESE producto/paquete (el LLM los ponía sin que el cliente confirmara). `unidad` obligatoria en el schema (inventaba "kg" para "2 de pan"). 100 tests OK.
- Failover: 429/503 → siguiente modelo de inmediato (sin reintento); timeout 8 s por llamada.
- Riesgo conocido: flash-lite a veces deforma una palabra ("gustarandía"). Raro; aceptable para el demo.

## GitHub
- Web del compañero: `kaiser-10/caserita-hackathon`, clonada en `../caserita-web`.
- El servicio se sincroniza a `voz/` en la rama `voz-backend` con `scripts/sync_web.sh`. PR borrador: https://github.com/kaiser-10/caserita-hackathon/pull/1
- Identidad git local: matta13 con email noreply de GitHub.

## Fase 5 — Endpoint y página de prueba ✅ (adelantada a la Fase 4)
- `app/main.py` FastAPI en **:8008** (la web usa :8000): `POST /text/turn`, `POST /voice/turn`, `POST /reset`, `GET /health`. CORS abierto. Timeout de turno 15 s → 504; LLM caído → 503 (la web cae a modo demo).
- `static/test.html` (mantener para hablar + texto), `CONTRATO_API.md`, `scripts/run.sh`, `scripts/prueba_integracion.sh`. 109 tests (API con agente mockeado).
- **Prueba real (corrida por el usuario):** "3 paltitas maduritas pa hoy" → CONFIRMAR_CONVERSION 0,6 kg (3,9 s); "sí" → agregar palta 0.6 nota maduras (2,6 s); voz sintética "un kilo de papas" → transcripción correcta y agregado (ASR 175 s = descarga + carga inicial de whisper small; latencia real pendiente Fase 4).
- **Web conectada:** `cerebroIA()` en `caserita.html`/`index.html` → `/text/turn` con la canasta de la página; fallback al modo demo; `?api=` para cambiar URL. PR #1 actualizado (rama reconstruida con merge de main, sin force push).
- Decisión: en el demo se usa el ASR de Chrome de la web; Whisper (`/voice/turn`) queda como alternativa.

## Fase 4 — Voz (ASR) ✅
- 20 audios del usuario (`data/audios/martin_*.wav`, no se versionan) + `esperado.json`. `scripts/eval_asr.py`: WER (números/unidades normalizados) y % producto correcto vía búsqueda.
- Hardware sin GPU → CPU int8. Comparación:
  | modelo | prompt | WER | producto | latencia media / p95 |
  |---|---|---|---|---|
  | small | listado del catálogo (v1) | 37 %* | 15/16 | 3,8 s / 4,2 s |
  | small | sin prompt | 23 % | 14/16 | 3,7 s / 5,7 s |
  | base | palabras clave | 44 % | 12/16 | 1,7 s |
  | **small** | **palabras clave (final)** | **16,5 %** | **16/16 (100 %)** | **3,6 s / 3,9 s** |
  | medium | — | — | — | detenido: > 9 min de CPU sin terminar 20 audios → inviable en vivo |
  (*v1 sin normalizar números.)
- **Hallazgo:** con el prompt tipo listado Whisper "repetía" el prompt en audios cortos ("Y un quesito" → "Queso, queso mantecoso en trozo, queso mantecoso laminado 25"; "¿Cuánto llevo?" → "Queso chanco laminado 25"). Peligroso (agregaría productos).
  Arreglo: prompt corto de palabras clave sin frases textuales ni formatos + **guardia en código** `parece_eco` (≥5 palabras seguidas del prompt → retranscribe sin prompt). Tests en `tests/test_asr.py`.
- **Decisión:** `small` int8 + prompt de palabras clave. En el demo la web usa el ASR de Chrome; Whisper queda en `/voice/turn` y en `static/test.html`.

## Fase 6 — Demo ✅
- `DEMO.md`: preparación, guion de 14 turnos, qué contar, plan B. `scripts/ensayo_demo.py` corre el guion por `/text/turn` imitando la web.
- **Ensayo 1** destapó 2 problemas: (a) "en trozo" → el LLM agregó ¼ kg sin preguntar y luego otro ¼ con el "sí" (0,5 kg); (b) un turno de 14,6 s por reintentar el mismo modelo tras timeout.
  Arreglos en código (`agent.py`): se descarta una cantidad que la clienta no mencionó (frase actual o anterior; "un/una" no cuenta en productos por kilo) salvo propuesta pendiente; no se re-agrega un producto agregado en el turno anterior si no se dijo cantidad. `llm.py`: timeout → siguiente modelo de inmediato, 6 s por llamada.
- **Ensayo 2:** 14 turnos OK (queso ¼ propuesto y confirmado; total $41.038 → aprobación de Carolina). Media 2,5 s, máx 4,1 s.
- Eval agente tras las guardias: 13/15 → 2 fallos analizados: cilantro (respondía sin herramienta → regla 7c) y un timeout de ambos Gemini bajo carga de CPU. Re-corridos: OK.
- Web: id de sesión nuevo por carga de página → "Reiniciar demo" limpia también la conversación del servicio.
- **Riesgo abierto:** sin key de Groq, si ambos Gemini fallan el turno lo responde el modo demo de la web.
