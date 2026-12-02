"""Herramientas, carro y validación de Caserita (Fase 2)."""
from __future__ import annotations

import json
import math
import unicodedata
from pathlib import Path

_DATA = Path(__file__).resolve().parent.parent / "data"
CATALOGO: dict[str, dict] = {p["id"]: p for p in json.loads((_DATA / "catalogo.json").read_text(encoding="utf-8"))}
NEGOCIO: dict = json.loads((_DATA / "negocio.json").read_text(encoding="utf-8"))
CLIENTE = NEGOCIO["cliente_demo"]
MONTO_APROBACION = CLIENTE["monto_requiere_aprobacion"]

ESPERANDO_POR_CODIGO = {
    "OK": None,
    "PRODUCTO_NO_EXISTE": None,
    "FALTA_CANTIDAD": "cantidad",
    "PROPONER_CANTIDAD": "confirmacion",
    "CANTIDAD_INVALIDA": "cantidad",
    "CONFIRMAR_CONVERSION": "confirmacion",
    "CONFIRMAR_CANTIDAD": "confirmacion",
    "SIN_STOCK": "confirmacion",  # None si no hay sustituto (ver datos["sustituto"])
    "NO_ESTA_EN_CARRO": None,
    "CARRO_VACIO": None,
    "RESUMEN_REQUERIDO": "confirmacion",
    "PROPUESTA": "confirmacion",
    "CONFIRMADO": None,
    "PENDIENTE_APROBACION": None,
    "ERROR": None,
    "ALERTA_FRAUDE": None,
}

# ---------------------------------------------------------------- formato
_PLURAL = {"kg": "kilos", "litro": "litros", "unidad": "unidades", "paquete": "paquetes", "docena": "docenas",
           "atado": "atados", "malla": "mallas", "bandeja": "bandejas", "caja": "cajas", "frasco": "frascos",
           "cabeza": "cabezas"}
_SINGULAR = {"kg": "kilo"}


def formato_precio(n) -> str:
    return "$" + f"{int(round(n)):,}".replace(",", ".")


def _num(x: float) -> str:
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def formato_cantidad(cantidad: float, unidad_venta: str) -> str:
    if unidad_venta == "kg":
        c = round(cantidad * 100) / 100
        if c == 0.25:
            return "un cuarto kilo"
        if c == 0.5:
            return "medio kilo"
        if c == 1:
            return "1 kilo"
        if c == 1.5:
            return "un kilo y medio"
        return f"{_num(c)} kilos"
    if abs(cantidad - 1) < 1e-9:
        return f"1 {unidad_venta}"
    return f"{_num(cantidad)} {_PLURAL.get(unidad_venta, unidad_venta + 's')}"


def _cantidad_corta(cantidad: float, unidad_venta: str) -> str:
    """Para mensajes de confirmación: '1 kg', '2 litros'."""
    if unidad_venta == "kg":
        return f"{_num(cantidad)} kg"
    if abs(cantidad - 1) < 1e-9:
        return f"1 {unidad_venta}"
    return f"{_num(cantidad)} {_PLURAL.get(unidad_venta, unidad_venta + 's')}"


def _sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower().strip()) if unicodedata.category(c) != "Mn")


def _r(x: float) -> int:
    return int(math.floor(x + 0.5))


def _kg(x: float) -> float:
    return round(x * 20) / 20


def _res(ok, codigo, mensaje, pregunta=None, datos=None, acciones=None) -> dict:
    return {"ok": ok, "codigo": codigo, "mensaje": mensaje, "pregunta": pregunta,
            "datos": datos if datos is not None else {}, "acciones": acciones if acciones is not None else []}


# ---------------------------------------------------------------- estado
class Sesion:
    def __init__(self):
        self.items: dict[str, dict] = {}
        self.resumen_leido = False
        self.estado = "abierto"
        # Propuesta pendiente de un "sí" del cliente. confirmado=true / agregar=true solo valen si coinciden con ella
        # (validación en código: el LLM no puede saltarse confirmaciones por su cuenta).
        self.pendiente: dict | None = None


SESIONES: dict[str, Sesion] = {}


def get_sesion(session_id: str) -> Sesion:
    if session_id not in SESIONES:
        SESIONES[session_id] = Sesion()
    return SESIONES[session_id]


def reset_sesion(session_id: str) -> Sesion:
    SESIONES[session_id] = Sesion()
    return SESIONES[session_id]


def _linea(id: str, it: dict) -> dict:
    p = CATALOGO[id]
    return {"id": id, "nombre": p["nombre"], "cantidad": it["cantidad"], "unidad": p["unidad_venta"],
            "precio": p["precio"], "subtotal": _r(p["precio"] * it["cantidad"]), "nota": it.get("nota")}


def _carro_dict(s: Sesion) -> dict:
    items = [_linea(i, it) for i, it in s.items.items()]
    total = sum(l["subtotal"] for l in items)
    return {"items": items, "total": total, "requiere_aprobacion": total > MONTO_APROBACION}


def _poner(s: Sesion, id: str, cantidad: float, nota, reemplazar: bool):
    prev = s.items.get(id)
    if prev and not reemplazar:
        cantidad = prev["cantidad"] + cantidad
        nota = nota or prev.get("nota")
    if CATALOGO[id]["unidad_venta"] == "kg":
        cantidad = round(cantidad * 100) / 100
    s.items[id] = {"cantidad": cantidad, "nota": nota}
    s.resumen_leido = False


# ---------------------------------------------------------------- herramientas
def buscar_productos(session_id: str, consulta: str) -> dict:
    from app.search import get_buscador  # perezoso
    r = get_buscador().buscar(consulta, k=3)
    productos = []
    for x in r.get("resultados", [])[:3]:
        p = CATALOGO.get(x["id"], {})
        productos.append({"id": x["id"], "nombre": x.get("nombre", p.get("nombre")),
                          "precio": x.get("precio", p.get("precio")),
                          "unidad_venta": x.get("unidad_venta", p.get("unidad_venta")),
                          "stock": x.get("stock", p.get("stock")), "sustituto": p.get("sustituto")})
    acl = r.get("aclaracion")
    datos = {"aclaracion": acl, "productos": productos}
    if acl:
        datos["esperando"] = "aclaracion"
        return _res(True, "OK", "Hace falta una aclaración.", acl.get("pregunta"), datos)
    return _res(True, "OK", f"{len(productos)} resultado(s).", None, datos)


_U_KG = {"kg", "kilo", "kilos", "kgs"}
_U_G = {"g", "gr", "grs", "gramo", "gramos"}
_U_UN = {"unidad", "unidades", "un", "uno", "unos"}
_U_OTRAS = {"litro": "litro", "litros": "litro", "l": "litro", "lt": "litro", "paquete": "paquete", "paquetes": "paquete",
            "docena": "docena", "docenas": "docena", "atado": "atado", "atados": "atado", "malla": "malla",
            "mallas": "malla", "bandeja": "bandeja", "bandejas": "bandeja", "caja": "caja", "cajas": "caja",
            "frasco": "frasco", "frascos": "frasco", "cabeza": "cabeza", "cabezas": "cabeza"}


def _norm_unidad(unidad, unidad_venta: str) -> str:
    if unidad is None:
        return unidad_venta
    u = _sin_tildes(str(unidad))
    if u in _U_KG:
        return "kg"
    if u in _U_G:
        return "g"
    if u in _U_UN:
        return "unidad"
    return _U_OTRAS.get(u, unidad_venta)


_PREG_UNIDAD = {"kg": "¿Cuántos kilos de {n} quiere?", "litro": "¿Cuántos litros de {n} quiere?",
                "unidad": "¿Cuántas unidades de {n} quiere?", "paquete": "¿Cuántos paquetes de {n} quiere?",
                "docena": "¿Cuántas docenas de {n} quiere?", "atado": "¿Cuántos atados de {n} quiere?",
                "malla": "¿Cuántas mallas de {n} quiere?", "bandeja": "¿Cuántas bandejas de {n} quiere?",
                "caja": "¿Cuántas cajas de {n} quiere?", "frasco": "¿Cuántos frascos de {n} quiere?",
                "cabeza": "¿Cuántas cabezas de {n} quiere?"}


def _preg_cantidad(p: dict) -> str:
    return _PREG_UNIDAD.get(p["unidad_venta"], "¿Cuántas unidades de {n} quiere?").format(n=p["nombre"])


def _nombre_corto(p: dict) -> str:
    return p["nombre"].split(" (")[0]


def agregar_al_carro(session_id: str, id: str, cantidad: float | None = None, unidad: str | None = None,
                     nota: str | None = None, confirmado: bool = False, reemplazar: bool = False) -> dict:
    s = get_sesion(session_id)
    p = CATALOGO.get(id)
    if p is None:
        return _res(False, "PRODUCTO_NO_EXISTE", f"No existe el producto '{id}'.")
    confirmado = bool(confirmado) and bool(s.pendiente) and s.pendiente.get("id") == id
    uv = p["unidad_venta"]
    if not p.get("stock", True):
        sust = CATALOGO.get(p.get("sustituto") or "")
        sd = None
        preg = None
        if sust:
            sd = {"id": sust["id"], "nombre": sust["nombre"], "precio": sust["precio"], "unidad_venta": sust["unidad_venta"]}
            preg = f"No me queda {_nombre_corto(p).lower()}. ¿Le sirve {_nombre_corto(sust).lower()} a {formato_precio(sust['precio'])} el {sust['unidad_venta']}?"
        else:
            preg = None
        return _res(False, "SIN_STOCK", f"{p['nombre']} sin stock.", preg, {"producto": _prod(p), "sustituto": sd})
    if cantidad is None:
        if p.get("cantidad_sugerida"):
            c = p["cantidad_sugerida"]
            sub = _r(p["precio"] * c)
            prop = {"id": id, "cantidad": c, "unidad": uv, "subtotal": sub}
            s.pendiente = {"tipo": "item", "id": id}
            return _res(False, "PROPONER_CANTIDAD", f"Sin cantidad; se propone {formato_cantidad(c, uv)}.",
                        f"¿Le parece {formato_cantidad(c, uv)}, {formato_precio(sub)}?", {"propuesta": prop, "producto": _prod(p)})
        return _res(False, "FALTA_CANTIDAD", "Falta la cantidad.", _preg_cantidad(p), {"producto": _prod(p)})

    cantidad = float(cantidad)
    u = _norm_unidad(unidad, uv)
    convertido = False
    if cantidad <= 0:
        return _res(False, "CANTIDAD_INVALIDA", "La cantidad debe ser mayor que cero.", _preg_cantidad(p), {"producto": _prod(p)})
    if u == "g":
        if uv == "kg":
            cantidad = cantidad / 1000
        else:
            return _res(False, "CANTIDAD_INVALIDA", f"{p['nombre']} no se vende por gramos.", _preg_cantidad(p), {"producto": _prod(p)})
    elif u == "unidad" and uv == "kg":
        peso = p.get("peso_aprox_unidad_kg")
        if not peso:
            return _res(False, "FALTA_CANTIDAD", f"{p['nombre']} se vende por kilo y no hay peso aproximado.",
                        _preg_cantidad(p), {"producto": _prod(p)})
        kg = max(0.25, _kg(cantidad * peso))
        sub = _r(p["precio"] * kg)
        prop = {"id": id, "cantidad": kg, "unidad": "kg", "subtotal": sub, "unidades": cantidad}
        if not confirmado:
            s.pendiente = {"tipo": "item", "id": id}
            return _res(False, "CONFIRMAR_CONVERSION", f"{_num(cantidad)} unidades equivalen a {kg} kg.",
                        f"{_num(cantidad)} {_nombre_corto(p).lower()} son más o menos {_num(kg)} kilos, {formato_precio(sub)}. ¿Se las agrego?",
                        {"propuesta": prop, "producto": _prod(p)})
        cantidad = kg
        convertido = True
    elif u == "kg" and uv != "kg":
        return _res(False, "CANTIDAD_INVALIDA", f"{p['nombre']} no se vende por kilo.", _preg_cantidad(p), {"producto": _prod(p)})
    if uv == "kg" and not convertido:
        cantidad = _kg(cantidad) if cantidad >= 0.025 else cantidad
        if cantidad <= 0:
            return _res(False, "CANTIDAD_INVALIDA", "La cantidad es muy pequeña.", _preg_cantidad(p), {"producto": _prod(p)})
    if not p.get("permite_decimales", True) and abs(cantidad - round(cantidad)) > 1e-9:
        return _res(False, "CANTIDAD_INVALIDA", f"{p['nombre']} solo se vende en cantidades enteras.",
                    _preg_cantidad(p), {"producto": _prod(p)})
    lo, hi = p.get("rango_normal", [0, math.inf])
    if not confirmado and not (lo <= cantidad <= hi):
        txt = formato_cantidad(cantidad, uv)
        s.pendiente = {"tipo": "item", "id": id}
        return _res(False, "CONFIRMAR_CANTIDAD", f"Cantidad fuera de lo normal: {txt}.",
                    f"¿Seguro que quiere {txt} de {_nombre_corto(p).lower()}?",
                    {"propuesta": {"id": id, "cantidad": cantidad, "unidad": uv, "subtotal": _r(p["precio"] * cantidad)},
                     "producto": _prod(p)})

    _poner(s, id, cantidad, nota, reemplazar)
    s.pendiente = None
    linea = _linea(id, s.items[id])
    acciones = []
    # La web FIJA la cantidad con "agregar" (no suma): siempre se envía el total del ítem.
    ag = {"tipo": "agregar", "id": id, "cantidad": linea["cantidad"]}
    if nota:
        ag["nota"] = nota
    acciones.append(ag)
    verbo = "Agregado" if not reemplazar else "Actualizado"
    msg = f"{verbo}: {_cantidad_corta(cantidad, uv)} de {_nombre_corto(p)}, {formato_precio(_r(p['precio'] * cantidad))}."
    return _res(True, "OK", msg, None, {"linea": linea, "carro": _carro_dict(s)}, acciones)


def _prod(p: dict) -> dict:
    return {"id": p["id"], "nombre": p["nombre"], "precio": p["precio"], "unidad_venta": p["unidad_venta"], "stock": p.get("stock", True)}


def quitar_del_carro(session_id: str, id: str, cantidad: float | None = None) -> dict:
    s = get_sesion(session_id)
    if id not in s.items:
        nombre = CATALOGO.get(id, {}).get("nombre", id)
        return _res(False, "NO_ESTA_EN_CARRO", f"{nombre} no está en el carro.")
    p = CATALOGO[id]
    actual = s.items[id]["cantidad"]
    s.resumen_leido = False
    if cantidad is None or cantidad >= actual - 1e-9:
        del s.items[id]
        accion = {"tipo": "quitar", "id": id}
        msg = f"Quitado: {p['nombre']}."
    else:
        s.items[id]["cantidad"] = round((actual - cantidad) * 100) / 100
        accion = {"tipo": "cantidad", "id": id, "cantidad": s.items[id]["cantidad"]}
        msg = f"Quitado: {_cantidad_corta(cantidad, p['unidad_venta'])} de {_nombre_corto(p)}."
    return _res(True, "OK", msg, None, {"carro": _carro_dict(s)}, [accion])


def _resumen_texto(carro: dict) -> str:
    if not carro["items"]:
        return "El carro está vacío."
    partes = [f"{formato_cantidad(l['cantidad'], l['unidad'])} de {_nombre_corto(CATALOGO[l['id']])}, {formato_precio(l['subtotal'])}"
              for l in carro["items"]]
    return f"Lleva: {'; '.join(partes)}. Total {formato_precio(carro['total'])}."


def ver_carro(session_id: str) -> dict:
    s = get_sesion(session_id)
    carro = _carro_dict(s)
    s.resumen_leido = True
    return _res(True, "OK", _resumen_texto(carro), None, carro, [{"tipo": "ver_carro"}])


def _paquete(session_id: str, items: list[dict], agregar: bool, etiqueta: str, pregunta_final: str | None, extra: dict,
             clave: str = "") -> dict:
    s = get_sesion(session_id)
    agregar = bool(agregar) and s.pendiente == {"tipo": "paquete", "clave": clave}
    lineas = []
    for it in items:
        p = CATALOGO.get(it["id"])
        if not p or not p.get("stock", True):
            continue
        lineas.append(_linea(it["id"], {"cantidad": it["cantidad"], "nota": None}))
    total = sum(l["subtotal"] for l in lineas)
    datos = {"items": lineas, "total": total, **extra}
    if pregunta_final:
        datos["pregunta_final"] = pregunta_final
    texto = "; ".join(f"{formato_cantidad(l['cantidad'], l['unidad'])} de {_nombre_corto(CATALOGO[l['id']])}" for l in lineas)
    if not agregar:
        s.pendiente = {"tipo": "paquete", "clave": clave}
        return _res(False, "PROPUESTA", f"{etiqueta}: {texto}. Total {formato_precio(total)}.", "¿Se lo agrego todo?", datos)
    acciones = []
    for l in lineas:
        _poner(s, l["id"], l["cantidad"], None, False)
        acciones.append({"tipo": "agregar", "id": l["id"], "cantidad": s.items[l["id"]]["cantidad"]})
    s.pendiente = None
    datos["carro"] = _carro_dict(s)
    return _res(True, "OK", f"Agregado: {texto}. Total {formato_precio(total)}.", pregunta_final, datos, acciones)


def lo_de_siempre(session_id: str, agregar: bool = False) -> dict:
    ls = NEGOCIO["lo_de_siempre"]
    return _paquete(session_id, ls["items"], agregar, "Lo de siempre", None, {"cliente": ls.get("cliente")}, "lo_de_siempre")


def agregar_receta(session_id: str, nombre: str, agregar: bool = False) -> dict:
    recetas = NEGOCIO["recetas"]
    clave = {_sin_tildes(k): k for k in recetas}.get(_sin_tildes(nombre or ""))
    if clave is None:
        return _res(False, "PRODUCTO_NO_EXISTE", f"No tengo la receta '{nombre}'.", None, {"recetas_disponibles": list(recetas)})
    r = recetas[clave]
    return _paquete(session_id, r["items"], agregar, f"Para {clave}", r.get("pregunta_final"), {"receta": clave}, "receta:" + clave)


def confirmar_pedido(session_id: str, cliente_confirmo: bool = False) -> dict:
    s = get_sesion(session_id)
    if not s.items:
        return _res(False, "CARRO_VACIO", "El carro está vacío.")
    if not s.resumen_leido or not cliente_confirmo:
        carro = _carro_dict(s)
        s.resumen_leido = True
        preg = "¿Le confirmo el pedido?"
        if carro["total"] > MONTO_APROBACION:
            preg += f" Como pasa de {formato_precio(MONTO_APROBACION)}, le pediré la aprobación a {CLIENTE['aprobador']}."
        return _res(False, "RESUMEN_REQUERIDO", _resumen_texto(carro), preg, carro, [{"tipo": "ver_carro"}])
    carro = _carro_dict(s)
    total = carro["total"]
    if total > MONTO_APROBACION:
        s.estado = "pendiente_aprobacion"
        return _res(True, "PENDIENTE_APROBACION",
                    f"Pedido por {formato_precio(total)} queda pendiente. Se avisó a {CLIENTE['aprobador']} para que lo apruebe.",
                    None, {"carro": carro, "total": total, "estado": s.estado},
                    [{"tipo": "confirmar", "estado": "pendiente_aprobacion", "total": total}])
    s.estado = "confirmado"
    return _res(True, "CONFIRMADO",
                f"Pedido confirmado por {formato_precio(total)}. Llega {CLIENTE['despacho']}, paga en {CLIENTE['pago']}.",
                None, {"carro": carro, "total": total, "estado": s.estado},
                [{"tipo": "confirmar", "estado": "confirmado", "total": total}])


# ---------------------------------------------------------------- LLM
def alerta_fraude(session_id: str, motivo: str = "") -> dict:
    """Posible estafa (llamada del banco, premios, piden comprar tarjetas/claves): avisa a la hija."""
    hija = NEGOCIO["cliente_demo"]["contacto_copia"]
    return _res(True, "ALERTA_FRAUDE", f"Se avisó a {hija} por posible estafa: {motivo}".strip(),
                None, {"motivo": motivo}, [{"tipo": "alerta_fraude"}])


def sincronizar_carro(session_id: str, items: list[dict]) -> bool:
    """Reemplaza el carro de la sesión por el que manda la web (fuente de verdad).
    items: [{"id","cantidad","nota"?}]. Ignora ids desconocidos. Devuelve True si hubo cambios."""
    s = get_sesion(session_id)
    nuevo = {}
    for it in items or []:
        if it.get("id") in CATALOGO and float(it.get("cantidad") or 0) > 0:
            nuevo[it["id"]] = {"cantidad": float(it["cantidad"]), "nota": it.get("nota")}
    viejo = {k: {"cantidad": float(v["cantidad"]), "nota": v.get("nota")} for k, v in s.items.items()}
    if nuevo == viejo:
        return False
    s.items = nuevo
    s.resumen_leido = False
    if s.estado != "abierto":
        s.estado = "abierto"
    return True


def _fn(name, desc, props=None, required=None):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props or {}, "required": required or []}}}


TOOLS_SCHEMA = [
    _fn("buscar_productos", "Busca productos del catálogo por lo que dijo el cliente. Úsela antes de agregar si no conoce el id.",
        {"consulta": {"type": "string", "description": "Frase del cliente, ej. 'paltas maduras'"}}, ["consulta"]),
    _fn("agregar_al_carro",
        "Agrega un producto al carro. Solo con cantidad dicha por el cliente; nunca inventar cantidades. "
        "Use confirmado=true solo tras el sí del cliente a una propuesta. reemplazar=true para cambiar la cantidad.",
        {"id": {"type": "string"}, "cantidad": {"type": "number"},
         "unidad": {"type": "string", "description": "Unidad TAL COMO la dijo el cliente: kilo, gramos, litro, paquete... "
                    "Si dijo solo un número sin unidad ('dame 2', '3 paltitas'), use 'unidad'. Nunca suponga kilos."},
         "nota": {"type": "string", "description": "ej. maduras, no tan maduras"},
         "confirmado": {"type": "boolean", "description": "true SOLO si el cliente acaba de decir sí a la propuesta de la herramienta para este mismo producto"},
         "reemplazar": {"type": "boolean", "description": "true si el cliente corrige la cantidad de algo que ya está en el carro"}},
        ["id", "unidad"]),
    _fn("quitar_del_carro", "Quita un producto del carro (completo o una cantidad).",
        {"id": {"type": "string"}, "cantidad": {"type": "number"}}, ["id"]),
    _fn("ver_carro", "Muestra y entrega el resumen hablado del carro con el total. Úsela para leer el pedido al cliente."),
    _fn("lo_de_siempre", "Propone (agregar=false) o agrega (agregar=true, tras el sí del cliente) la compra habitual del cliente.",
        {"agregar": {"type": "boolean"}}),
    _fn("agregar_receta", "Propone (agregar=false) o agrega (agregar=true, tras el sí) los ingredientes de una receta, ej. cazuela.",
        {"nombre": {"type": "string"}, "agregar": {"type": "boolean"}}, ["nombre"]),
    _fn("confirmar_pedido", "Confirma el pedido. Primero lea el resumen; use cliente_confirmo=true solo si el cliente dijo sí explícito a confirmarlo.",
        {"cliente_confirmo": {"type": "boolean"}}),
    _fn("alerta_fraude", "Úsela si el cliente menciona llamadas del banco, premios, que le pidieron claves, códigos o comprar tarjetas de regalo. Avisa a la hija.",
        {"motivo": {"type": "string"}}),
]

_FUNCS = {f.__name__: f for f in (buscar_productos, agregar_al_carro, quitar_del_carro, ver_carro, lo_de_siempre,
                                  agregar_receta, confirmar_pedido, alerta_fraude)}


def ejecutar(session_id: str, nombre: str, args: dict) -> dict:
    try:
        f = _FUNCS.get(nombre)
        if f is None:
            return _res(False, "ERROR", f"Herramienta desconocida: {nombre}")
        import inspect
        validos = set(inspect.signature(f).parameters) - {"session_id"}
        kw = {k: v for k, v in (args or {}).items() if k in validos}
        return f(session_id, **kw)
    except Exception as e:  # noqa: BLE001
        return _res(False, "ERROR", str(e))
