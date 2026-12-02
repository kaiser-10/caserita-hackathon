"""Evalúa app/search.py contra un set de frases. Uso: .venv/bin/python scripts/eval_busqueda.py"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app.search as S  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default=None)
    ap.add_argument("--archivo", default="data/eval_busqueda.json")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()

    casos = json.loads((ROOT / a.archivo).read_text(encoding="utf-8"))
    b = S.Buscador(model_name=a.modelo or S.MODEL_NAME)

    n_id = h1 = h3 = n_acl = ok_acl = espurias = 0
    tiempos, fallos, detalle = [], [], []
    for c in casos:
        t0 = time.perf_counter()
        r = b.buscar(c["frase"], k=3)
        tiempos.append(time.perf_counter() - t0)
        esp = c["esperado"]
        acl = r["aclaracion"]
        top = [x["id"] for x in r["resultados"]]
        top_s = " ".join(f"{x['id']}:{x['score']:.2f}" for x in r["resultados"])
        acl_s = acl["tipo"] if acl else "-"
        ok = False
        aviso = ""
        if esp.startswith("ACLARAR:"):
            n_acl += 1
            ok = bool(acl) and acl["tipo"] == esp.split(":", 1)[1]
            ok_acl += ok
        else:
            n_id += 1
            in3 = esp in top
            h3 += in3
            if acl and esp not in acl["opciones"]:
                espurias += 1
                ok1 = False
            elif acl:
                aviso = " (aviso: aclaracion con id esperado en opciones)"
                ok1 = top[:1] == [esp]
            else:
                ok1 = top[:1] == [esp]
            h1 += ok1
            ok = ok1
            if not in3:
                ok = False
        if not ok:
            fallos.append(f"{c['frase']} | {esp} | {top_s} | {acl_s}{aviso}")
        elif aviso and a.verbose:
            fallos.append(f"[aviso] {c['frase']} | {esp} | {top_s} | {acl_s}{aviso}")
        if a.verbose:
            print(f"{'OK ' if ok else 'XX '}{c['frase']} -> {top_s} | acl={acl_s}")
        detalle.append({"frase": c["frase"], "esperado": esp, "ok": ok, "top": r["resultados"],
                        "aclaracion": acl})

    pct = lambda x, n: f"{100 * x / n:.1f}%" if n else "n/a"
    print(f"Modelo: {b.model_name}")
    print(f"Casos: {len(casos)} (con id: {n_id}, aclarar: {n_acl})")
    print(f"Hit@1: {h1}/{n_id} ({pct(h1, n_id)})")
    print(f"Hit@3: {h3}/{n_id} ({pct(h3, n_id)})")
    print(f"Aclaraciones acertadas: {ok_acl}/{n_acl}")
    print(f"Aclaraciones espurias: {espurias}")
    print(f"Tiempo medio por consulta: {1000 * sum(tiempos) / max(len(tiempos), 1):.1f} ms")
    if fallos:
        print("\nFallos (frase | esperado | top3 | aclaracion):")
        for f in fallos:
            print("  " + f)
    out = ROOT / "data" / "cache" / "eval_busqueda_ultimo.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "modelo": b.model_name, "n": len(casos), "hit1": h1, "hit3": h3, "n_id": n_id,
        "aclaraciones_ok": ok_acl, "n_aclarar": n_acl, "espurias": espurias,
        "ms_medio": 1000 * sum(tiempos) / max(len(tiempos), 1), "casos": detalle,
    }, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
