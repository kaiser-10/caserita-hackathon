"""Evaluación end-to-end del agente sobre conversaciones guionadas."""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import agent, llm, tools  # noqa: E402


def evaluar(conv, pausa, verbose):
    sid = "eval_" + conv["nombre"]
    agent.reset(sid)
    detalle, acc_vistas, lat, motivos = [], set(), [], []
    for t in conv["turnos"]:
        try:
            r = agent.turno(sid, t, None)
        except llm.LLMError as e:
            motivos.append(f"LLMError: {e}")
            break
        lat.append(r["debug"]["ms"])
        for ac in r["acciones"]:
            acc_vistas.add(ac.get("tipo"))
        detalle.append({"cliente": t, "caserita": r["respuesta_texto"], "tool_calls": r["debug"]["tool_calls"],
                        "esperando": r["esperando"], "ms": r["debug"]["ms"], "proveedor": r["debug"]["proveedor"]})
        if verbose:
            print(f"  cliente : {t}\n  caserita: {r['respuesta_texto']}")
            for tc in r["debug"]["tool_calls"]:
                print(f"    tool {tc['nombre']}({tc['args']}) -> {tc['codigo']}")
            print(f"    esperando={r['esperando']} ms={r['debug']['ms']} [{r['debug']['proveedor']}]")
        time.sleep(pausa)
    s = tools.get_sesion(sid)
    real = {i: it["cantidad"] for i, it in s.items.items()}
    esp = conv.get("carro_esperado", {})
    if set(real) != set(esp):
        motivos.append(f"carro {real} != esperado {esp}")
    else:
        for i, c in esp.items():
            if abs(real[i] - c) > 0.051:
                motivos.append(f"cantidad de {i}: {real[i]} != {c}")
    if conv.get("estado_esperado") and s.estado != conv["estado_esperado"]:
        motivos.append(f"estado {s.estado} != {conv['estado_esperado']}")
    for a in conv.get("acciones_requeridas", []):
        if a not in acc_vistas:
            motivos.append(f"falta acción {a}")
    for i, txt in (conv.get("notas_esperadas") or {}).items():
        nota = (s.items.get(i, {}).get("nota") or "")
        if txt.lower() not in nota.lower():
            motivos.append(f"nota de {i}: '{nota}' no contiene '{txt}'")
    return {"nombre": conv["nombre"], "ok": not motivos, "motivos": motivos, "carro": real, "turnos": detalle}, lat


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--archivo", default=str(ROOT / "data" / "eval_agente.json"))
    ap.add_argument("--solo", action="append")
    ap.add_argument("--max", type=int)
    ap.add_argument("--pausa", type=float, default=1.0)
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    convs = json.loads(Path(a.archivo).read_text(encoding="utf-8"))
    if a.solo:
        convs = [c for c in convs if c["nombre"] in a.solo]
    if a.max:
        convs = convs[:a.max]
    res, lats = [], []
    for c in convs:
        print(f"== {c['nombre']}")
        r, lat = evaluar(c, a.pausa, a.verbose)
        res.append(r)
        lats += lat
        print(("OK" if r["ok"] else "FALLO: " + " | ".join(r["motivos"])))
    ok = sum(r["ok"] for r in res)
    print(f"\nConversaciones OK: {ok}/{len(res)}  turnos: {len(lats)}")
    if lats:
        ls = sorted(lats)
        p95 = ls[min(len(ls) - 1, int(0.95 * len(ls)))]
        print(f"Latencia por turno: media {sum(ls)/len(ls):.0f} ms, p95 {p95} ms")
    print(f"Llamadas LLM: {llm.STATS['llamadas']} por proveedor {llm.STATS['por_proveedor']} fallos {llm.STATS['fallos']}")
    out = ROOT / "data" / "cache" / "eval_agente_ultimo.json"
    out.write_text(json.dumps({"resultados": res, "stats": llm.STATS}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
