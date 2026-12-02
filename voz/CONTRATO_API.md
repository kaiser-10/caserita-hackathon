# Contrato API — Servicio de voz Caserita

Servicio Python (FastAPI) en `voz/`. Puerto **8008** (la web usa 8000).

```bash
cd voz
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt   # solo la primera vez
# poner la key de Gemini en voz/apikey.env (una línea; nunca se sube a git)
scripts/run.sh                       # → http://localhost:8008  (página de prueba en /)
```

## Cómo lo usa la web (`caserita.html`)

Ya está conectado en `cerebroIA()` (sección 5):

- `CONFIG.cerebro = 'ia'`. La URL del servicio sale de `urlServicioVoz()`:
  - `?api=https://...` en la URL la activa y queda guardada en el navegador. `?api=no` la borra.
  - En `localhost` se usa por defecto `http://localhost:8008`.
  - En la página publicada (GitHub Pages) **sin** `?api` no se llama a ningún servicio: modo demo puro, sin permisos raros del navegador.
- Para probar la página publicada desde otros dispositivos: `scripts/tunel.sh` (túnel https de Cloudflare) imprime el link listo.
- Cada turno envía el texto reconocido por Chrome y **la canasta de la página**. La página es la fuente de verdad: si la señora quita algo con ✕ o con Deshacer, el servicio se entera en el turno siguiente.
- Si el servicio no responde en 12 s, o responde con un error, la página usa su **modo demo** como antes. El demo nunca se queda mudo.
- Cuando llega `confirmar`, la página ya habla y avisa a Carolina con `confirmarPedido()`. Por eso se omite el texto del servicio, para no hablar dos veces.

## `POST /text/turn`

```json
{"session_id": "web-ab12cd34", "texto": "quiero 3 paltitas maduritas pa' hoy",
 "carro": [{"id": "leche", "cantidad": 2, "nota": null}]}
```
`carro` es opcional. Si viene, reemplaza el carro del servicio para esa sesión.

Respuesta `200`:
```json
{
  "transcripcion": "quiero 3 paltitas maduritas pa' hoy",
  "respuesta_texto": "3 paltas son más o menos 0,6 kilos, $2.394. ¿Se las agrego?",
  "acciones": [],
  "productos_mostrar": [{"id": "palta", "nombre": "Paltas", "precio": 3990, "unidad_venta": "kg", "stock": true}],
  "carro": {"items": [{"id": "leche", "nombre": "Leche entera", "cantidad": 2, "unidad": "litro", "precio": 1190, "subtotal": 2380, "nota": null}], "total": 2380},
  "esperando": "confirmacion",
  "ms": {"asr": 0, "agente": 1830, "total": 1835}
}
```

## `POST /voice/turn` (alternativa con Whisper local)
`multipart/form-data` con los campos `audio` (webm/ogg/wav), `session_id` y `carro` (JSON en texto, opcional). Responde igual que `/text/turn`, y `transcripcion` trae lo que entendió Whisper.

## Otros
- `POST /reset` con `{"session_id": "..."}` borra el historial y el carro de esa sesión.
- `GET /health` devuelve `{"ok": true, "proveedores": [...], "asr_cargado": false}`.
- Errores: `400` texto vacío · `429` más de 40 turnos por minuto · `503` LLM no disponible · `504` el turno pasó de 15 s · `500` error interno. Ante cualquiera de ellos, la web usa el modo demo.

## Acciones (mismo formato que `aplicar()` de la web)

| acción | significado |
|---|---|
| `{"tipo":"agregar","id":"papa","cantidad":1.5,"nota":"maduras"?}` | **Fija** la cantidad total del producto en la canasta. No suma. `nota` es opcional. |
| `{"tipo":"cantidad","id":"papa","cantidad":0.5}` | Cambia la cantidad de un producto que ya está (quita parcial). |
| `{"tipo":"quitar","id":"papa"}` | Saca el producto. |
| `{"tipo":"confirmar","estado":"confirmado"\|"pendiente_aprobacion","total":45230}` | La clienta confirmó explícitamente después de oír el resumen. Si pasa de $40.000, queda pendiente de aprobación de Carolina. |
| `{"tipo":"alerta_fraude"}` | Mencionó banco, claves, premios o tarjetas de regalo: avisar a la hija. |
| `{"tipo":"ver_carro"}` | Se leyó el resumen. La web puede ignorarla. |

`cerebroIA()` agrega `{"tipo":"mostrar_producto","id"}` cuando la respuesta trae productos pero no toca la canasta, por ejemplo con "¿cuánto está la palta?".

## `esperando`
`null` · `"cantidad"` (preguntó cuánto) · `"aclaracion"` (qué queso o qué pan) · `"confirmacion"` (espera un sí o un no: conversión de unidades, cantidad rara, sustituto, lo de siempre o receta, o confirmar el pedido). La web puede usarlo, por ejemplo, para abrir el micrófono sola.

## Reglas que el servicio garantiza en código (no solo en el prompt)
- Nunca agrega sin cantidad: pregunta, o propone ¼ kg en el queso en trozo.
- "3 paltas" de un producto por kilo se convierte a kilos y pide confirmación.
- Cantidades fuera de lo normal (20 kg de papas) piden confirmación.
- Sin stock: ofrece el sustituto (cilantro → perejil).
- Lo de siempre y las recetas primero se proponen y se agregan solo después del "sí".
- Para confirmar el pedido, primero lee el resumen y luego espera un "sí" explícito. Si pasa de $40.000, lo aprueba Carolina.
