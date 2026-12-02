# PROGRESO — Caserita (servicio de voz)

## Fase 0 — Setup ✅
- Hardware: sin GPU NVIDIA (Intel UHD integrada), 8 núcleos, 15 GB RAM. Docker disponible.
- Python: venv `.venv` con **Python 3.11** (el sistema trae 3.14; se evita por compatibilidad de wheels de torch/ctranslate2). torch CPU.
- **Decisión:** búsqueda vectorial en memoria con numpy (39 productos; Qdrant no aporta y agrega un contenedor al demo).
- **Decisión ASR (pendiente de medir en Fase 4):** sin GPU → faster-whisper `small`/`medium` en `int8` CPU.
- Estructura: `app/`, `scripts/`, `tests/`, `static/`, `specs/` (especificaciones para delegar), `requirements.txt`, `.env.example`, `.gitignore`.
- **Bloqueo:** falta `.env` con `GEMINI_API_KEY` / `GROQ_API_KEY` (necesario desde Fase 3).

## Fase 1 — Embeddings y búsqueda (en curso)
- Spec: `specs/FASE1_busqueda.md`.
- `data/eval_busqueda.json`: 89 casos (diminutivos, glosario, ASR, trampas, sin stock, cantidades, 8 aclaraciones); cubre los 39 ids.

## Fase 2 — Herramientas (adelantada en paralelo; no depende de los pesos de búsqueda)
- Spec: `specs/FASE2_tools.md`. `app/tools.py` + `tests/test_tools.py`: **91/91 tests OK**.
- Decisión: `confirmar_pedido` sin resumen devuelve el resumen + acción `ver_carro` (el frontend muestra el carro mientras se lee).
- Decisión: `lo_de_siempre` y `agregar_receta` son de 2 pasos (`agregar=false` propone, `agregar=true` tras el "sí").
- Pendiente Fase 5: SIN_STOCK sin sustituto → `esperando=null`.
- **Integración con la web** (`kaiser-10/caserita-hackathon`, clonada en `../caserita-web`): la web usa ASR de Chrome y tiene el enchufe `cerebroIA(texto, estado)` → `{decir, acciones}`.
  - Decisión: acción `agregar` lleva la cantidad TOTAL (la web fija, no suma); quita parcial → `{"tipo":"cantidad"}`. Tests actualizados (91/91).
  - Decisión: el carro de la web es la fuente de verdad → el endpoint recibirá `carro` en cada turno y sincronizará la sesión.
