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
