"""Conversación por consola con la Caserita."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import agent, llm, tools  # noqa: E402

SID = "cli"


def mostrar_carro(c):
    if not c["items"]:
        print("  [carro vacío]")
        return
    for l in c["items"]:
        nota = f" ({l['nota']})" if l.get("nota") else ""
        print(f"  - {l['nombre']}: {tools._num(l['cantidad'])} {l['unidad']}{nota} = {tools.formato_precio(l['subtotal'])}")
    print(f"  total: {tools.formato_precio(c['total'])}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    agent.reset(SID)
    print("Caserita (comandos: /reset /carro /salir)")
    while True:
        try:
            t = input("Usted> ").strip()
        except EOFError:
            break
        if not t:
            continue
        if t == "/salir":
            break
        if t == "/reset":
            agent.reset(SID)
            print("  [reiniciado]")
            continue
        if t == "/carro":
            mostrar_carro(agent._carro_estado(SID))
            continue
        try:
            r = agent.turno(SID, t)
        except llm.LLMError as e:
            print(f"  [error LLM] {e}")
            continue
        print(f"Caserita> {r['respuesta_texto']}")
        if r["acciones"]:
            print(f"  acciones: {r['acciones']}")
        print(f"  carro: {tools.formato_precio(r['carro']['total'])} ({len(r['carro']['items'])} ítems) | esperando: {r['esperando']}")
        if a.debug:
            d = r["debug"]
            print(f"  [debug] {d['proveedor']} | {d['llamadas_llm']} llamadas LLM | {d['ms']} ms")
            for tc in d["tool_calls"]:
                print(f"    tool {tc['nombre']}({tc['args']}) -> {tc['codigo']}")


if __name__ == "__main__":
    main()
