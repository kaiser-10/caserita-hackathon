# Spec Fase 2 — Herramientas, carro y validación (`app/tools.py`)

Python: `.venv/bin/python`. Datos: `data/catalogo.json`, `data/negocio.json` (no modificar).
Búsqueda: `from app.search import get_buscador` → `get_buscador().buscar(frase, k=3)` devuelve
`{"consulta", "aclaracion": None|{"tipo","pregunta","opciones":[ids]}, "resultados":[{"id","nombre","precio","unidad_venta","stock","score",...}]}`.
**Importar el buscador de forma perezosa** (dentro de `buscar_productos`) para que los tests del carro no carguen el modelo.

## Formato común de retorno de TODAS las herramientas
```python
{
  "ok": bool,               # True si la operación se realizó
  "codigo": str,            # ver tabla de códigos
  "mensaje": str,           # texto breve para el agente (en español, usted)
  "pregunta": str | None,   # pregunta sugerida para el cliente si hay que preguntar algo
  "datos": dict,            # info estructurada (producto, propuesta, carro, etc.)
  "acciones": list,         # acciones para el frontend (vacía si no cambia nada)
}
```

## Códigos
| codigo | cuándo | esperando (lo usa Fase 5) |
|---|---|---|
| OK | operación hecha | null |
| PRODUCTO_NO_EXISTE | id desconocido | null |
| FALTA_CANTIDAD | no hay cantidad | cantidad |
| PROPONER_CANTIDAD | queso en trozo sin cantidad → propone `cantidad_sugerida` | confirmacion |
| CANTIDAD_INVALIDA | decimal en producto que no permite decimales, o cantidad ≤ 0 | cantidad |
| CONFIRMAR_CONVERSION | pidió unidades de un producto por kg → propone kg | confirmacion |
| CONFIRMAR_CANTIDAD | fuera de `rango_normal` | confirmacion |
| SIN_STOCK | stock false → ofrece `sustituto` | confirmacion (si hay sustituto) / null |
| NO_ESTA_EN_CARRO | quitar algo que no está | null |
| CARRO_VACIO | confirmar con carro vacío | null |
| RESUMEN_REQUERIDO | confirmar sin resumen leído/sin confirmación explícita | confirmacion |
| PROPUESTA | lo_de_siempre / receta sin `agregar=True` | confirmacion |
| CONFIRMADO | pedido confirmado (≤ $40.000) | null |
| PENDIENTE_APROBACION | pedido > $40.000 → queda esperando aprobación de la hija | null |

Mapa exportado: `ESPERANDO_POR_CODIGO = {codigo: "cantidad"|"confirmacion"|"aclaracion"|None}`.

## Acciones para el frontend (alineadas con caserita.html de kaiser-10/caserita-hackathon)
```json
{"tipo":"agregar","id":"papa","cantidad":3}                     // FIJA la cantidad total del ítem (la web hace ex.cantidad = a.cantidad)
{"tipo":"agregar","id":"palta","cantidad":0.6,"nota":"maduras"} // nota opcional
{"tipo":"cantidad","id":"papa","cantidad":1.5}                  // cambia la cantidad de un ítem existente (quita parcial)
{"tipo":"quitar","id":"papa"}                                   // quita el ítem completo
{"tipo":"ver_carro"}
{"tipo":"confirmar","estado":"confirmado"|"pendiente_aprobacion","total":12345}
```
Reemplazar cantidad = un solo `agregar` con el total nuevo.

## Estado (en memoria)
```python
SESIONES: dict[str, Sesion]  # get_sesion(session_id) crea si no existe; reset_sesion(session_id)
Sesion: items: dict[id, {"cantidad": float, "nota": str|None}], resumen_leido: bool, estado: "abierto"|"confirmado"|"pendiente_aprobacion"
```
Cualquier cambio del carro pone `resumen_leido=False`.
Cantidades en kg se redondean a 0.05 (`round(x*20)/20`), mínimo 0.25 kg tras conversión. Precios/subtotales en int CLP (`round(precio*cantidad)`).

## Funciones (todas con `session_id: str` como primer parámetro)

### `buscar_productos(session_id, consulta: str) -> dict`
Llama al buscador, `datos = {"aclaracion": ..., "productos": top3 [{"id","nombre","precio","unidad_venta","stock","sustituto"}]}`.
Si hay aclaración → `codigo="OK"`, `pregunta = aclaracion.pregunta`, `datos["esperando"]="aclaracion"`. Sin acciones.

### `agregar_al_carro(session_id, id: str, cantidad: float|None = None, unidad: str|None = None, nota: str|None = None, confirmado: bool = False, reemplazar: bool = False) -> dict`
Orden de validación:
1. id inexistente → PRODUCTO_NO_EXISTE.
2. `stock == False` → SIN_STOCK, `datos={"producto":..., "sustituto": {id,nombre,precio,unidad_venta} | None}`, pregunta "No me queda cilantro. ¿Le sirve perejil a $500 el atado?".
3. cantidad None:
   - si `cantidad_sugerida` → PROPONER_CANTIDAD con `datos["propuesta"]={"id","cantidad":0.25,"unidad":"kg","subtotal"}`; pregunta "¿Le parece un cuarto kilo, $2.498?".
   - si no → FALTA_CANTIDAD, pregunta según `unidad_venta` ("¿Cuántos kilos de Papas quiere?", "¿Cuántos litros…?", "¿Cuántas unidades…?", "¿Cuántos paquetes…?", etc.).
4. Normalizar `unidad` (None, "kg","kilo(s)","g","gr","gramo(s)","unidad(es)","un","litro(s)","paquete(s)","docena(s)","atado(s)","malla(s)","bandeja(s)","caja(s)","frasco(s)","cabeza(s)") a una de: `kg`, `g`, `unidad`, o la `unidad_venta` del producto. None ⇒ unidad_venta.
   - `g` y unidad_venta kg → cantidad/1000 (sin confirmar).
   - `unidad` y unidad_venta kg: si `peso_aprox_unidad_kg` → propuesta kg = redondeo(cantidad*peso), mínimo 0.25; si `confirmado=False` → CONFIRMAR_CONVERSION con `datos["propuesta"]` y pregunta "3 paltas son más o menos 0,6 kilos, $2.394. ¿Se las agrego?"; si `confirmado=True` agrega la cantidad en kg. Si no hay peso aprox → FALTA_CANTIDAD preguntando kilos.
   - `kg` en producto que no es por kg → CANTIDAD_INVALIDA con pregunta por su unidad_venta.
5. Decimal y `permite_decimales == False` → CANTIDAD_INVALIDA. cantidad ≤ 0 → CANTIDAD_INVALIDA.
6. Fuera de `rango_normal` y `confirmado=False` → CONFIRMAR_CANTIDAD ("¿Seguro que quiere 20 kilos de papas?").
7. Agregar (suma a lo existente; si `reemplazar=True` reemplaza). `nota` se guarda (ej. "maduras", "no tan maduras").
   Retorno OK: `datos={"linea": {"id","nombre","cantidad","unidad","precio","subtotal","nota"}, "carro": ver_carro_dict}`,
   mensaje "Agregado: 1 kg de Papas, $1.290." Acciones: `[agregar]` o `[quitar, agregar]` si reemplazó.

### `quitar_del_carro(session_id, id: str, cantidad: float|None = None) -> dict`
No está → NO_ESTA_EN_CARRO. cantidad None o ≥ existente → quita completo. Acción `quitar`.

### `ver_carro(session_id) -> dict`
`datos={"items":[linea...], "total": int, "requiere_aprobacion": total > monto_requiere_aprobacion}`; pone `resumen_leido=True`. Acción `[{"tipo":"ver_carro"}]`.
`mensaje` = resumen hablado: "Lleva: 1 kg de Papas, $1.290; 2 litros de Leche entera, $2.380. Total $3.670."
Formato de cantidades hablado: 0.25→"un cuarto kilo", 0.5→"medio kilo", 1→"1 kilo", 1.5→"un kilo y medio", otros "0,75 kilos". Unidades no-kg: "2 litros", "1 paquete", "1 atado", plural simple. Precio con separador de miles con punto: `$40.000`.
Exportar helper `formato_precio(n)` y `formato_cantidad(cantidad, unidad_venta)`.

### `lo_de_siempre(session_id, agregar: bool = False) -> dict`
Lee `negocio.lo_de_siempre` (solo ítems con stock). `agregar=False` → PROPUESTA con `datos["items"]` (líneas con subtotal) y total, pregunta "¿Se lo agrego todo?". `agregar=True` → agrega cada ítem (sin validaciones de rango; con `confirmado=True`), devuelve OK con una acción `agregar` por ítem.

### `agregar_receta(session_id, nombre: str, agregar: bool = False) -> dict`
Igual que lo_de_siempre pero con `negocio.recetas[nombre]` (normalizar nombre: minúsculas, sin tildes). Receta desconocida → PRODUCTO_NO_EXISTE con recetas disponibles. Incluir `datos["pregunta_final"]` (ej. "¿La carne ya la tiene?"); en OK la `pregunta` es la pregunta_final.

### `confirmar_pedido(session_id, cliente_confirmo: bool = False) -> dict`
1. Carro vacío → CARRO_VACIO.
2. Si `resumen_leido == False` o `cliente_confirmo == False` → RESUMEN_REQUERIDO: devuelve el resumen (igual que ver_carro, que además marca resumen_leido=True) y pregunta "¿Le confirmo el pedido?". Si total > 40.000 agrega a la pregunta: "Como pasa de $40.000, le pediré la aprobación a Carolina (hija)."
3. Si leído y confirmó: total > `cliente_demo.monto_requiere_aprobacion` → PENDIENTE_APROBACION, estado sesión "pendiente_aprobacion", mensaje que se avisó a Carolina para aprobar. Si no → CONFIRMADO con despacho y pago de `cliente_demo` ("Llega mañana entre 10 y 12, paga en efectivo al recibir."). Acción `confirmar` con estado y total.

## Para el LLM (Fase 3)
- `TOOLS_SCHEMA`: lista en formato OpenAI `{"type":"function","function":{"name","description","parameters"}}` para las 7 funciones (SIN `session_id`, que lo inyecta el agente). Descripciones cortas en español que expliquen cuándo usarla (ej. agregar_al_carro: "Solo con cantidad dicha por el cliente; nunca inventar cantidades. Use confirmado=true solo tras el sí del cliente a una propuesta.").
- `ejecutar(session_id: str, nombre: str, args: dict) -> dict`: despacha, ignora args desconocidos, captura excepciones y devuelve `{"ok":False,"codigo":"ERROR","mensaje":str(e),...}`.

## Criterio de aceptación
`tests/test_tools.py` (pytest) pasa: cubre cada código de la tabla, conversión paltas 3 unidades → 0.6 kg, queso trozo sin cantidad → 0.25, cilantro → sustituto perejil, decimales en leche → CANTIDAD_INVALIDA, 20 kg papas → CONFIRMAR_CANTIDAD, flujo confirmar (sin resumen → RESUMEN_REQUERIDO; con resumen y sí → CONFIRMADO), pedido > $40.000 → PENDIENTE_APROBACION, lo_de_siempre y cazuela con agregar False/True, acciones en formato correcto, reemplazar → [quitar, agregar].
