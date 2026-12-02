"""Ensayo del guion del demo por POST /text/turn (stack real: FastAPI + agente + Gemini).

Simula la web: envía en cada turno la canasta que quedó del turno anterior.
Por defecto corre la app en proceso (TestClient). Con --url usa un servidor ya levantado (ej. http://localhost:8008).
Uso: .venv/bin/python scripts/ensayo_demo.py [--url URL] [--con-carolina]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

GUION = [
    "Hola Caserita, buenos días",
    "Quiero lo de siempre",
    "Sí, agrégelo",
    "Y un quesito",
    "Mantecoso",
    "En trozo",
    "Ya, un cuarto está bien",
    "Quiero hacer una cazuela",
    "Sí",
    "No, la carne ya la tengo. Y café también",
    "Dos frascos",
    "Eso sería todo",
    "Sí, confirmo",
]
EXTRA_CAROLINA = "Agrégueme tres docenas de huevos"  # se inserta antes de "Eso sería todo" con --con-carolina


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=None)
    ap.add_argument("--con-carolina", action="store_true", help="agrega huevos para pasar $40.000 y mostrar la aprobación")
    ap.add_argument("--pausa", type=float, default=0.5)
    args = ap.parse_args()

    guion = list(GUION)
    if args.con_carolina:
        guion.insert(guion.index("Eso sería todo"), EXTRA_CAROLINA)

    if args.url:
        def post(path, body):
            req = urllib.request.Request(args.url.rstrip("/") + path, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read())
    else:
        from fastapi.testclient import TestClient
        from app.main import app
        cliente = TestClient(app)
        cliente.__enter__()  # dispara el startup (precarga del buscador)

        def post(path, body):
            r = cliente.post(path, json=body)
            return r.status_code, r.json()

    sid = f"ensayo-{int(time.time())}"
    post("/reset", {"session_id": sid})
    carro_web: list[dict] = []
    tiempos = []
    for i, frase in enumerate(guion, 1):
        t = time.time()
        status, r = post("/text/turn", {"session_id": sid, "texto": frase, "carro": carro_web})
        ms = int((time.time() - t) * 1000)
        tiempos.append(ms)
        if status != 200:
            print(f"{i:>2}. [{ms} ms] ERROR {status} {r}")
            continue
        # la web aplica las acciones y su canasta queda como la del servicio
        carro_web = [{"id": it["id"], "cantidad": it["cantidad"], "nota": it.get("nota")} for it in r["carro"]["items"]]
        acc = ", ".join(f"{a['tipo']} {a.get('id', '')} {a.get('cantidad', '')}".strip() for a in r["acciones"]) or "-"
        print(f"{i:>2}. [{ms:>5} ms] Clienta : {frase}")
        print(f"              Caserita: {r['respuesta_texto']}")
        print(f"              acciones: {acc} | esperando: {r['esperando']} | total: ${r['carro']['total']:,}".replace(",", "."))
        time.sleep(args.pausa)

    orden = sorted(tiempos)
    print(f"\nTurnos: {len(tiempos)}  media {sum(tiempos) // len(tiempos)} ms  p95 {orden[min(len(orden) - 1, int(.95 * len(orden)))]} ms  máx {orden[-1]} ms")


if __name__ == "__main__":
    main()
