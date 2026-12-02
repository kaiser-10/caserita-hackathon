"""Agente de Caserita: loop de tool calling sobre app.llm + app.tools."""
from __future__ import annotations

import json
import re
import time

from app import llm, tools
from app.prompt import construir_system_prompt

MAX_TOOL_CALLS = 5

# Señales de estafa: si aparecen y el LLM no llamó alerta_fraude, se llama igual (validación en código).
_FRAUDE_RE = re.compile(
    r"\b(banco|clave|contrasena|tarjetas? de regalo|gift ?cards?|premio|me gane|transferencia|transferir|"
    r"deposit(o|ar)|codigo de verificacion|codigo que me (llego|mandaron))\b")


# "Nunca asumir cantidades" en código: si el LLM pasa una cantidad pero la clienta no mencionó ninguna
# (ni en esta frase ni en la anterior) y no hay una propuesta pendiente de ese producto, se descarta la cantidad
# y la herramienta pregunta o propone (p. ej. queso en trozo → ¼ kg con confirmación).
_CANTIDAD_RE = re.compile(
    r"\b(\d+([.,]\d+)?|un|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|medio|media|mitad|mita|"
    r"cuarto|kilos?|kg|gramos?|litros?|docenas?|paquetes?|atados?|mallas?|bandejas?|cajas?|cajitas?|frascos?|cabezas?|"
    r"luca|lucas)\b")


def _sin_tildes(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", (t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


_ARTICULO_RE = re.compile(r"\b(un|una|uno)\b")


def _menciona_cantidad(*textos: str, por_kg: bool = False) -> bool:
    """En productos por kilo, "un/una" es artículo ("un queso en trozo"), no cantidad."""
    for t in textos:
        if not t:
            continue
        t = _sin_tildes(t)
        if por_kg:
            t = _ARTICULO_RE.sub(" ", t)
        if _CANTIDAD_RE.search(t):
            return True
    return False


def _sospecha_fraude(texto: str) -> bool:
    import unicodedata
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return bool(_FRAUDE_RE.search(t))

HISTORIAL: dict[str, list[dict]] = {}
_ESPERANDO: dict[str, str | None] = {}   # esperando del turno anterior
_SITUACION: dict[str, str] = {}          # última situación de herramienta del turno anterior
_AGREGADOS: dict[str, set] = {}          # ids agregados en el turno anterior (evita doble agregado con un "sí")
_SYSTEM: str | None = None


def _system() -> str:
    global _SYSTEM
    if _SYSTEM is None:
        _SYSTEM = construir_system_prompt()
    return _SYSTEM


def reset(session_id: str) -> None:
    HISTORIAL.pop(session_id, None)
    _ESPERANDO.pop(session_id, None)
    _SITUACION.pop(session_id, None)
    _AGREGADOS.pop(session_id, None)
    tools.reset_sesion(session_id)


def _carro_estado(session_id: str) -> dict:
    """Estado del carro sin marcar resumen_leido."""
    c = tools._carro_dict(tools.get_sesion(session_id))
    return {"items": c["items"], "total": c["total"]}


def _contexto(session_id: str) -> str:
    c = _carro_estado(session_id)
    if c["items"]:
        partes = []
        for l in c["items"]:
            s = f"{l['id']} x {tools._num(l['cantidad'])} {l['unidad']}"
            if l.get("nota"):
                s += f" ({l['nota']})"
            partes.append(s)
        carro = "; ".join(partes) + f". Total {tools.formato_precio(c['total'])}"
    else:
        carro = "vacío"
    txt = f"CARRO ACTUAL: {carro}"
    if _SITUACION.get(session_id):
        txt += f"\nÚLTIMA SITUACIÓN: {_SITUACION[session_id]}"
    return txt


def _limpiar(t: str) -> str:
    t = (t or "").replace("*", "").replace("#", "")
    t = re.sub(r"\s*\n\s*", " ", t)
    t = re.sub(r"[ \t]{2,}", " ", t).strip()
    return t or "¿Me lo puede repetir, por favor?"


def _prod_simple(p: dict) -> dict:
    return {"id": p["id"], "nombre": p["nombre"], "precio": p["precio"],
            "unidad_venta": p["unidad_venta"], "stock": p.get("stock", True)}


def _productos_de(res: dict) -> list[dict]:
    d = res.get("datos") or {}
    out = []
    for p in d.get("productos") or []:
        out.append(_prod_simple(p))
    for k in ("producto", "linea", "propuesta"):
        v = d.get(k)
        if isinstance(v, dict) and v.get("id") in tools.CATALOGO:
            out.append(_prod_simple(tools.CATALOGO[v["id"]]))
    return out


def turno(session_id: str, texto: str, carro_web: list[dict] | None = None) -> dict:
    t0 = time.time()
    if carro_web is not None:
        tools.sincronizar_carro(session_id, carro_web)
    hist = HISTORIAL.setdefault(session_id, [])
    messages = [{"role": "system", "content": _system() + "\n\n" + _contexto(session_id)}]
    messages += llm.recortar_historial([{"role": "system", "content": ""}] + hist, 10)[1:]
    messages.append({"role": "user", "content": texto})

    acciones: list[dict] = []
    llamadas: list[dict] = []
    mostrar: list[dict] = []
    ultimo_res: dict | None = None
    n_llm = 0
    proveedor = ""
    final = ""

    while True:
        forzar = len(llamadas) >= MAX_TOOL_CALLS
        msg, proveedor = llm.chat(messages, tools=tools.TOOLS_SCHEMA, tool_choice="none" if forzar else None)
        n_llm += 1
        tcs = getattr(msg, "tool_calls", None)
        if not tcs or forzar:
            final = msg.content or ""
            break
        messages.append(msg.model_dump(exclude_none=True))
        for tc in tcs:
            nombre = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
                if not isinstance(args, dict):
                    raise ValueError
                if (nombre == "agregar_al_carro" and not args.get("reemplazar")
                        and args.get("id") in _AGREGADOS.get(session_id, set())
                        and not (tools.get_sesion(session_id).pendiente or {}).get("id") == args.get("id")
                        and not _menciona_cantidad(texto)):
                    res = {"ok": True, "codigo": "OK", "pregunta": None, "datos": {}, "acciones": [],
                           "mensaje": "Ese producto ya se agregó en el turno anterior; no se agregó de nuevo."}
                    llamadas.append({"nombre": nombre, "args": args, "codigo": "DUPLICADO_EVITADO"})
                    messages.append({"role": "tool", "tool_call_id": tc.id,
                                     "content": json.dumps({k: v for k, v in res.items() if k != "acciones"}, ensure_ascii=False)})
                    continue
                if nombre == "agregar_al_carro" and args.get("cantidad") is not None:
                    pend = tools.get_sesion(session_id).pendiente or {}
                    previo = next((m["content"] for m in reversed(hist) if m.get("role") == "user"), "")
                    por_kg = tools.CATALOGO.get(args.get("id"), {}).get("unidad_venta") == "kg"
                    if pend.get("id") != args.get("id") and not _menciona_cantidad(texto, previo, por_kg=por_kg):
                        args = {k: v for k, v in args.items() if k not in ("cantidad", "unidad", "confirmado")}
                        args["_cantidad_descartada"] = True
                res = tools.ejecutar(session_id, nombre, {k: v for k, v in args.items() if not k.startswith("_")})
            except (ValueError, TypeError):
                args = {}
                res = {"ok": False, "codigo": "ERROR", "mensaje": "argumentos inválidos", "pregunta": None,
                       "datos": {}, "acciones": []}
            llamadas.append({"nombre": nombre, "args": args, "codigo": res.get("codigo")})
            acciones += res.get("acciones") or []
            ultimo_res = res
            ps = _productos_de(res)
            if nombre == "buscar_productos" or ps:
                if nombre == "buscar_productos":
                    mostrar += ps
                elif ps:
                    mostrar = ps  # el producto de la última herramienta con datos
            visible = {k: v for k, v in res.items() if k != "acciones"}
            messages.append({"role": "tool", "tool_call_id": tc.id,
                             "content": json.dumps(visible, ensure_ascii=False)})

    if _sospecha_fraude(texto) and not any(l["nombre"] == "alerta_fraude" for l in llamadas):
        res = tools.alerta_fraude(session_id, texto)
        llamadas.append({"nombre": "alerta_fraude", "args": {"motivo": texto}, "codigo": res["codigo"], "forzado": True})
        acciones += res["acciones"]

    # productos_mostrar sin duplicados, máx 3
    vistos, pm = set(), []
    for p in mostrar:
        if p["id"] not in vistos:
            vistos.add(p["id"])
            pm.append(p)
    pm = pm[:3]

    texto_final = _limpiar(final)

    # esperando
    esperando = _ESPERANDO.get(session_id)
    if ultimo_res is not None:
        cod = ultimo_res.get("codigo")
        d = ultimo_res.get("datos") or {}
        if llamadas[-1]["nombre"] == "buscar_productos" and d.get("aclaracion"):
            esperando = "aclaracion"
        elif cod == "SIN_STOCK" and not d.get("sustituto"):
            esperando = None
        else:
            esperando = tools.ESPERANDO_POR_CODIGO.get(cod)
        pregunta = ultimo_res.get("pregunta") or ""
        _SITUACION[session_id] = f"{cod}" + (f" - {pregunta}" if pregunta else "")
    else:
        if not texto_final.rstrip().endswith("?"):
            esperando = None
        if esperando is None:
            _SITUACION.pop(session_id, None)
    _ESPERANDO[session_id] = esperando
    _AGREGADOS[session_id] = {a["id"] for a in acciones if a.get("tipo") == "agregar"}

    hist.append({"role": "user", "content": texto})
    hist.append({"role": "assistant", "content": texto_final})

    return {
        "respuesta_texto": texto_final,
        "acciones": acciones,
        "productos_mostrar": pm,
        "carro": _carro_estado(session_id),
        "esperando": esperando,
        "debug": {"tool_calls": llamadas, "proveedor": proveedor, "llamadas_llm": n_llm,
                  "ms": int((time.time() - t0) * 1000)},
    }
