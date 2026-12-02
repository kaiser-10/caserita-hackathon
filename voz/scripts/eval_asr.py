"""Evalúa el ASR (faster-whisper) con los audios de data/audios/.

Métricas: WER (jiwer, texto normalizado) y % de producto correcto pasando la transcripción por la búsqueda.
Uso: .venv/bin/python scripts/eval_asr.py [--modelo small] [--sin-prompt] [--beam 1] [--verbose]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("'", "")
    t = re.sub(r"[^\w\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    # Equivalencias para no castigar formato (1 = un, kg = kilo, para = pa)
    eq = {"1": "un", "una": "un", "uno": "un", "2": "dos", "3": "tres", "4": "cuatro", "5": "cinco",
          "kg": "kilo", "kilos": "kilo", "para": "pa", "nomas": "no mas", "si": "si"}
    return " ".join(eq.get(w, w) for w in t.split())


def chequear_producto(esperado, texto: str, buscador) -> tuple[bool | None, str]:
    """Devuelve (acierto | None si no aplica, detalle)."""
    if esperado is None:
        return None, "-"
    n = norm(texto)
    if esperado == "lo_de_siempre":
        return ("de siempre" in n), "frase 'lo de siempre'"
    if isinstance(esperado, str) and esperado.startswith("receta:"):
        receta = esperado.split(":", 1)[1]
        return (receta in n), f"receta {receta}"
    r = buscador.buscar(texto, k=3)
    top = [x["id"] for x in r["resultados"]]
    acl = (r["aclaracion"] or {}).get("tipo")
    if isinstance(esperado, str) and esperado.startswith("ACLARAR:"):
        return (acl == esperado.split(":", 1)[1]), f"aclaracion={acl}"
    if isinstance(esperado, list):
        return all(e in top for e in esperado), f"top3={top}"
    return (bool(top) and top[0] == esperado), f"top1={top[0] if top else None}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default=os.environ.get("ASR_MODEL", "small"))
    ap.add_argument("--sin-prompt", action="store_true")
    ap.add_argument("--beam", type=int, default=1)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    os.environ["ASR_MODEL"] = args.modelo
    import jiwer
    from app import asr
    from app.search import get_buscador

    casos = json.loads((ROOT / "data/audios/esperado.json").read_text(encoding="utf-8"))
    buscador = get_buscador()

    t0 = time.time()
    modelo = asr.get_modelo()
    carga_ms = int((time.time() - t0) * 1000)
    prompt = None if args.sin_prompt else asr.initial_prompt()

    reintentos = 0

    def transcribir(ruta: Path) -> tuple[str, int]:
        nonlocal reintentos
        r = asr.transcribir_archivo(str(ruta), prompt=prompt, beam_size=args.beam)
        reintentos += int(r["reintento_sin_prompt"])
        return r["texto"], r["ms"]

    transcribir(ROOT / "data/audios" / casos[0]["archivo"])  # calentamiento

    refs, hyps, tiempos, filas = [], [], [], []
    aciertos = aplica = 0
    for c in casos:
        ruta = ROOT / "data/audios" / c["archivo"]
        texto, ms = transcribir(ruta)
        ok, det = chequear_producto(c.get("producto_esperado"), texto, buscador)
        refs.append(norm(c["texto"]))
        hyps.append(norm(texto) or "_")
        tiempos.append(ms)
        if ok is not None:
            aplica += 1
            aciertos += int(ok)
        filas.append({"archivo": c["archivo"], "ref": c["texto"], "hyp": texto, "ms": ms,
                      "wer": round(jiwer.wer(norm(c["texto"]), norm(texto) or "_"), 3),
                      "producto_ok": ok, "detalle": det, "esperado": c.get("producto_esperado")})

    wer = jiwer.wer(refs, hyps)
    tiempos_ord = sorted(tiempos)
    p95 = tiempos_ord[min(len(tiempos_ord) - 1, int(0.95 * len(tiempos_ord)))]
    etiqueta = f"{args.modelo}{' sin-prompt' if args.sin_prompt else ''} beam={args.beam}"
    print(f"Modelo: {etiqueta}   carga: {carga_ms} ms")
    print(f"Audios: {len(casos)}   WER: {wer:.1%}   Producto correcto: {aciertos}/{aplica} ({aciertos / max(aplica, 1):.0%})")
    print(f"Reintentos sin prompt (eco detectado): {reintentos}")
    print(f"Latencia ASR por audio: media {sum(tiempos) // len(tiempos)} ms, p95 {p95} ms")
    for f in filas:
        marca = {True: "OK ", False: "MAL", None: " - "}[f["producto_ok"]]
        if args.verbose or f["producto_ok"] is False or f["wer"] > 0.3:
            print(f"  {marca} {f['archivo']} wer={f['wer']:.2f} {f['ms']}ms | ref: {f['ref']} | asr: {f['hyp']} | {f['detalle']}")

    out = ROOT / "data/cache" / f"eval_asr_{args.modelo.replace('/', '_')}{'_sinprompt' if args.sin_prompt else ''}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"modelo": etiqueta, "wer": wer, "producto": [aciertos, aplica], "carga_ms": carga_ms,
                               "ms_media": sum(tiempos) // len(tiempos), "ms_p95": p95, "filas": filas},
                              ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
