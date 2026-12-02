"""ASR mínimo con faster-whisper (la Fase 4 lo afinará)."""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASR_MODEL = os.environ.get("ASR_MODEL", "small")

_MODELO = None
_PROMPT = None


def get_modelo():
    global _MODELO
    if _MODELO is None:
        from faster_whisper import WhisperModel
        _MODELO = WhisperModel(ASR_MODEL, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
    return _MODELO


def modelo_cargado() -> bool:
    return _MODELO is not None


def initial_prompt() -> str:
    global _PROMPT
    if _PROMPT is None:
        palabras: list[str] = []
        vistos: set[str] = set()

        def add(w: str) -> None:
            k = w.strip().lower()
            if k and k not in vistos:
                vistos.add(k)
                palabras.append(w.strip())

        try:
            for p in json.loads((ROOT / "data" / "catalogo.json").read_text(encoding="utf-8")):
                sin = p.get("sinonimos") or []
                if sin:
                    add(sin[0])
                add(p.get("nombre", ""))
            neg = json.loads((ROOT / "data" / "negocio.json").read_text(encoding="utf-8"))
            for k in (neg.get("glosario") or {}):
                add(k)
        except Exception:
            pass
        _PROMPT = ("Pedido de verdulería en Chile: " + ", ".join(palabras))[:600]
    return _PROMPT


def transcribir(audio: bytes, sufijo: str = ".webm") -> dict:
    t0 = time.time()
    model = get_modelo()
    with tempfile.NamedTemporaryFile(suffix=sufijo or ".webm", delete=False) as f:
        f.write(audio)
        ruta = f.name
    try:
        segs, info = model.transcribe(ruta, language="es", vad_filter=True,
                                      vad_parameters={"min_silence_duration_ms": 1500},
                                      initial_prompt=initial_prompt(), beam_size=1)
        texto = " ".join(s.text.strip() for s in segs).strip()
    finally:
        try:
            os.unlink(ruta)
        except OSError:
            pass
    return {"texto": texto, "ms": int((time.time() - t0) * 1000), "idioma": getattr(info, "language", "es")}
