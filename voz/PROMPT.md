# Proyecto: asistente de compras por voz "Caserita" para adultos mayores chilenos

Eres el **orquestador** (Opus). Diseñas, decides y revisas; delegas el trabajo mecánico:
- `implementador` (Sonnet): escribir módulos a partir de una especificación tuya.
- `datos` (Haiku): generar sets de prueba, sinónimos, fixtures, transformar JSON.
- `tester` (Haiku): correr evaluaciones/tests y resumir métricas y fallos.

Reglas de delegación:
- Antes de delegar, escribe una especificación concreta (archivo, funciones, firmas, formato de entrada/salida, criterio de aceptación).
- Tú analizas los fallos que reporte `tester` y decides el arreglo; no delegues decisiones de diseño.
- Lanza en paralelo las tareas independientes.
- Mantén `PROGRESO.md` con fases completadas, métricas y decisiones.

## Contexto
- Mañana hay una **presentación/demo**. Prioridad: que el flujo completo funcione de forma estable con el guion del demo. Nada de sobre-ingeniería.
- Mi compañero hace el ecommerce (frontend + botón). Yo hago el servicio de voz. Su frontend espera **acciones** con este formato:
  `{"tipo":"agregar","id":"papa","cantidad":1}` (también: `"quitar"`, y lo que definas para ver carro/confirmar; documéntalo).
- Datos (no los modifiques sin preguntarme, salvo agregar sinónimos con mi aprobación):
  - `data/catalogo.json`: 39 productos (id, nombre, categoria, unidad_venta, precio, permite_decimales, rango_normal, stock, sustituto, sinonimos, peso_aprox_unidad_kg, cantidad_sugerida, grupo).
  - `data/negocio.json`: aclaraciones (queso, formato de queso, pan), trampas, lo_de_siempre de la señora Rosa, recetas (cazuela, ensalada), glosario chileno, madurez, cliente_demo (pedidos > $40.000 requieren aprobación de la hija).
- LLM: **solo APIs gratis**. Principal Gemini (Google AI Studio, endpoint compatible con OpenAI: `https://generativelanguage.googleapis.com/v1beta/openai/`); respaldo Groq (`https://api.groq.com/openai/v1`, modelo `openai/gpt-oss-120b`). Keys en `.env` (`GEMINI_API_KEY`, `GEMINI_MODEL`, `GROQ_API_KEY`, `GROQ_MODEL`). Verifica el nombre del modelo Gemini Flash disponible listando los modelos con la API; no lo inventes. Cuida la cuota: no hagas llamadas innecesarias en los evals.
- Todo lo demás local: embeddings, ASR (faster-whisper), TTS.

## Fase 0 — Setup (tú)
- Revisa el entorno (Python, GPU con `nvidia-smi`, Docker). Elige: Qdrant en Docker o, si no hay Docker, búsqueda en memoria con numpy (39 productos: numpy basta; prefiérelo si simplifica).
- Estructura: `app/` (search.py, tools.py, llm.py, agent.py, asr.py, main.py), `scripts/`, `tests/`, `data/`, `static/test.html`, `requirements.txt`, `.env.example`, `.gitignore` (con `.env`).

## Fase 1 — Embeddings y búsqueda
Spec para `implementador`:
- `app/search.py`: modelo `intfloat/multilingual-e5-base` (prefijos `passage:` / `query:`), texto indexable = nombre + categoría + sinónimos. Búsqueda híbrida: score semántico + fuzzy (`rapidfuzz`) + bonus por coincidencia exacta de sinónimo. Normaliza tildes y minúsculas. Devuelve top-k con score.
- Los productos con `"grupo":"queso"` o la palabra suelta "pan" deben poder devolver una señal de **aclaración** (según `negocio.json`) en vez de elegir uno.

Para `datos`: `data/eval_busqueda.json` con ~80 casos `{"frase","esperado"}` (o `"esperado":"ACLARAR:queso"` / `"ACLARAR:pan"`), cubriendo: diminutivos, glosario, sinónimos, errores de ASR, trampas ("tomates frescos", "te pido unas paltas"), productos sin stock, frases con cantidad incluida.

`scripts/eval_busqueda.py` → Hit@1, Hit@3, aciertos de aclaración, lista de fallos.
**Criterio:** Hit@3 ≥ 95% y Hit@1 ≥ 85%. Itera (pesos, normalización, sinónimos propuestos para mi aprobación, cambio a `multilingual-e5-large` o `BAAI/bge-m3` si hace falta). Muéstrame las métricas antes de seguir.

## Fase 2 — Herramientas y validación
- `app/tools.py`: `buscar_productos`, `agregar_al_carro(id, cantidad, unidad)`, `quitar_del_carro`, `ver_carro`, `lo_de_siempre`, `agregar_receta(nombre)`, `confirmar_pedido`. Carro en memoria por `session_id`.
- Validación **en código** (no solo en el prompt): sin cantidad → error `FALTA_CANTIDAD` con pregunta sugerida; decimales solo si `permite_decimales`; si dicen unidades en un producto por kg, convertir con `peso_aprox_unidad_kg` y devolver `CONFIRMAR_CONVERSION`; fuera de `rango_normal` → `CONFIRMAR_CANTIDAD`; sin stock → ofrecer `sustituto`; queso en trozo sin cantidad → proponer `cantidad_sugerida`; `confirmar_pedido` exige confirmación previa explícita y aplica la regla de > $40.000.
- Cada herramienta que cambia el carro devuelve también la **acción** en el formato del frontend.
- `tests/test_tools.py` con pytest (lo puede escribir `datos`, lo corre `tester`).

## Fase 3 — Agente (texto) con Gemini + respaldo Groq
- `app/llm.py`: cliente OpenAI-compatible con failover Gemini → Groq, timeout, temperatura baja, historial recortado (system + últimos ~10 mensajes).
- `app/agent.py`: loop de tool calling (máx. 5 llamadas por turno). Tú escribes el **system prompt**: usted, frases cortas, una pregunta a la vez, nunca asumir cantidades, confirmar cada producto con cantidad + unidad + precio, máx. 3 opciones, leer resumen y total antes de confirmar, reglas de `negocio.json` (cárgalo y pásalo en el prompt).
- `scripts/agente_cli.py` para conversar por consola.
- Para `datos`: `data/eval_agente.json` con ~15 conversaciones guionadas (lo de siempre, cazuela, queso ambiguo, "dame 2" de pan, cilantro sin stock, cambiar de opinión, quitar producto, pedido > $40.000, "3 paltitas maduritas pa' hoy").
- `scripts/eval_agente.py`: corre las conversaciones y verifica el carro final esperado. Ojo con la cuota gratis: córrelo completo pocas veces.

## Fase 4 — Voz (ASR)
- `app/asr.py`: faster-whisper, idioma `es`, `vad_filter=True` con silencios largos (~1500 ms), `initial_prompt` generado automáticamente desde sinónimos del catálogo + glosario (cuida el largo). Tamaño según hardware (GPU: `large-v3`; CPU: `small`/`medium` con `int8`); mide latencia y elige.
- Yo grabaré audios en `data/audios/*.wav` con `data/audios/esperado.json` (`{"archivo","texto","producto_esperado"}`). Si aún no existen, crea el script y la plantilla y pídemelos.
- `scripts/eval_asr.py`: WER (`jiwer`) y, más importante, **% de producto correcto** pasando la transcripción por la búsqueda. Si falla, propón ajustes al `initial_prompt` o a la normalización.

## Fase 5 — Endpoint y página de prueba
- `app/main.py` (FastAPI): `POST /voice/turn` (multipart: `audio`, `session_id`) → ASR → agente → JSON:
  `{"transcripcion","respuesta_texto","acciones":[...],"productos_mostrar":[...],"carro":{"items","total"},"esperando":null|"cantidad"|"aclaracion"|"confirmacion"}`.
  También `POST /text/turn` (mismo flujo sin audio, para depurar y como plan B en el demo). CORS abierto para el demo.
- `static/test.html`: botón grande "mantener para hablar" (MediaRecorder), muestra transcripción, respuesta, productos con precio y carro; reproduce la respuesta con `speechSynthesis` del navegador en `es-CL` o `es-*` (TTS sin instalar nada). Fuente grande.
- Documenta en `CONTRATO_API.md` el formato para mi compañero.

## Fase 6 — Demo
- `DEMO.md`: guion de 2–3 minutos (saludo → lo de siempre → queso ambiguo → cazuela → cantidad faltante → resumen y confirmación), comandos para levantar todo y plan B (endpoint de texto).
- Ensayo: corre el guion por `/text/turn` y reporta tiempos por turno.

## Cómo trabajar conmigo
- Al final de cada fase: resumen de 5–10 líneas con métricas y qué necesitas de mí. Espera mi OK antes de la siguiente fase, salvo en las fases 1→2 si las métricas cumplen el criterio.
- Si algo bloquea (keys, audios, Docker), pídelo y avanza con lo que no depende de eso.
- Commits pequeños por fase si hay git; nunca commitees `.env`.

Empieza por la Fase 0 y la Fase 1.
