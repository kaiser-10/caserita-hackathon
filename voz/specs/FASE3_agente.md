# Spec Fase 3 — LLM con failover + agente con tool calling

Python: `.venv/bin/python`. Ya existen (NO modificar salvo indicación): `app/tools.py` (herramientas, `TOOLS_SCHEMA`, `ejecutar`, `sincronizar_carro`, `ESPERANDO_POR_CODIGO`, `get_sesion`, `reset_sesion`), `app/prompt.py` (`construir_system_prompt()`, lo escribe el orquestador), `app/search.py`.

## Claves (IMPORTANTE)
- Las keys están en `apikey.env` (y opcionalmente `.env`) en la raíz. **NUNCA imprimir, loguear ni escribir el valor de una key** (tampoco en excepciones: si un error de la API incluye la key, no la muestres).
- `apikey.env` puede tener líneas `CLAVE=valor` **o** una línea suelta sin `=`: una línea suelta se interpreta como `GEMINI_API_KEY`.
- Cargar con una función propia `cargar_env()` (no dependas solo de python-dotenv para el caso de la línea suelta). Variables de entorno ya definidas tienen prioridad.

## 1. `app/llm.py`
```python
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai/"
GROQ_BASE = "https://api.groq.com/openai/v1"
# Proveedores en orden. GEMINI_MODEL default "gemini-3.5-flash-lite"; GEMINI_FALLBACK_MODEL default "gemini-3.1-flash-lite";
# GROQ_MODEL default "openai/gpt-oss-120b". Un proveedor sin key se omite.

class LLMError(Exception): ...

def chat(messages: list[dict], tools: list[dict] | None = None, tool_choice: str | None = None,
         temperature: float = 0.2, timeout: float = 20.0) -> tuple[openai_message, str]:
    """Prueba cada proveedor (gemini principal → gemini fallback → groq).
    Por proveedor: 1 reintento ante 429/503/timeout con espera corta (1.5 s). Si todos fallan → LLMError.
    Devuelve (message, nombre_proveedor_modelo)."""

def recortar_historial(messages, max_mensajes=10) -> list[dict]:
    """Conserva el system (posición 0) + los últimos max_mensajes mensajes user/assistant (texto),
    sin cortar en medio de un par tool_call/tool (nunca empezar con un mensaje role=tool)."""
```
- Clientes `openai.OpenAI(api_key=..., base_url=..., timeout=..., max_retries=0)` creados una vez (lazy).
- Contador global simple `STATS = {"llamadas": 0, "por_proveedor": {}, "fallos": {}}` para el eval.

## 2. `app/agent.py`
```python
MAX_TOOL_CALLS = 5

def turno(session_id: str, texto: str, carro_web: list[dict] | None = None) -> dict:
    """Un turno del cliente. Devuelve:
    {
      "respuesta_texto": str,
      "acciones": [...],            # concatenación en orden de las acciones de todas las herramientas del turno
      "productos_mostrar": [...],   # productos de buscar_productos y/o el producto de la última herramienta que traiga datos.producto/linea/propuesta: [{"id","nombre","precio","unidad_venta","stock"}], sin duplicados, máx 3
      "carro": {"items": [...], "total": int},   # estado final (de tools, sin marcar resumen_leido: NO llamar ver_carro para esto; usar un helper que no cambie el estado)
      "esperando": None|"cantidad"|"aclaracion"|"confirmacion",
      "debug": {"tool_calls": [{"nombre","args","codigo"}], "proveedor": str, "llamadas_llm": int, "ms": int}
    }"""

def reset(session_id: str) -> None  # borra historial y carro
```
- Si `carro_web` no es None → `tools.sincronizar_carro(session_id, carro_web)` antes de nada.
- Historial por sesión en memoria (`HISTORIAL: dict[str, list]`), solo mensajes user/assistant de TEXTO (los tool calls del turno no se guardan entre turnos, para que el recorte sea simple). Al inicio de cada turno el agente arma: `[system] + recortar(historial) + [user]`.
- Contexto dinámico: agregar al final del system (o como segundo mensaje system) una línea `CARRO ACTUAL: ...` con el carro (id, cantidad, nota) o "vacío", y `ÚLTIMA SITUACIÓN: <codigo y pregunta de la última herramienta del turno anterior>` si existía. Esto ayuda a interpretar "sí"/"no".
- Loop: llamar `llm.chat(messages, tools=TOOLS_SCHEMA)`. Si trae `tool_calls`: agregar el mensaje assistant (con tool_calls) y por cada call ejecutar `tools.ejecutar(session_id, name, json.loads(arguments))` → mensaje `{"role":"tool","tool_call_id":id,"content":json.dumps(resultado sin "acciones", ensure_ascii=False)}`. Contar llamadas; al llegar a MAX_TOOL_CALLS, hacer una última llamada con `tool_choice="none"` para obtener el texto. Si no trae tool_calls → texto final.
- Argumentos JSON inválidos → resultado `{"ok":false,"codigo":"ERROR","mensaje":"argumentos inválidos"}`.
- `esperando`: según la ÚLTIMA herramienta ejecutada en el turno: `ESPERANDO_POR_CODIGO[codigo]`; si `buscar_productos` devolvió aclaración → "aclaracion"; SIN_STOCK sin sustituto → None. Si no hubo herramientas y el texto termina en "?" → dejar el `esperando` del turno anterior si lo había, si no None.
- Limpieza del texto final: quitar `*`, `#`, saltos de línea múltiples. Si viene vacío → "¿Me lo puede repetir, por favor?".
- Si `llm.LLMError` → propagar (el endpoint responderá 503 y la web usará su modo demo).

## 3. `scripts/agente_cli.py`
Conversación por consola: `session_id` "cli", muestra respuesta, acciones, carro (total) y `esperando`; comandos `/reset`, `/carro`, `/salir`; `--debug` muestra tool_calls y proveedor.

## 4. `scripts/eval_agente.py`
- Lee `data/eval_agente.json`: lista de
  `{"nombre": str, "turnos": [str, ...], "carro_esperado": {id: cantidad}, "estado_esperado": "abierto"|"confirmado"|"pendiente_aprobacion" (opcional, default no se verifica), "acciones_requeridas": ["alerta_fraude", ...] (opcional), "notas_esperadas": {id: "maduras"} (opcional)}`.
- Por conversación: `session_id` nuevo, `agent.reset`, correr los turnos en orden (`carro_web=None`), y comparar:
  - carro final == esperado (mismos ids; cantidades con tolerancia ±0.051),
  - estado de sesión (si se pide), acciones requeridas presentes en algún turno, notas contienen el texto esperado (case-insensitive).
- Flags: `--solo <nombre>` (repetible), `--max N`, `--pausa 1.0` (segundos entre turnos, para la cuota), `--verbose` (imprime cada turno: cliente / caserita / tool_calls / esperando).
- Salida: por conversación OK/FALLO con motivo; resumen: conversaciones OK x/y, turnos totales, latencia media y p95 por turno, llamadas LLM totales y por proveedor (de `llm.STATS`). Escribir detalle a `data/cache/eval_agente_ultimo.json`.

## Criterio de aceptación
- `scripts/agente_cli.py` conversa y modifica el carro.
- `scripts/eval_agente.py --solo <una>` corre end-to-end. **Ahorrar cuota**: durante el desarrollo, no correr el eval completo más de 1 vez; probar con 2–3 conversaciones.
