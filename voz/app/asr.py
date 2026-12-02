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


def get_modelo():
    global _MODELO
    if _MODELO is None:
        from faster_whisper import WhisperModel
        _MODELO = WhisperModel(ASR_MODEL, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
    return _MODELO


def modelo_cargado() -> bool:
    return _MODELO is not None


# Prompt corto de palabras clave del dominio (no el listado del catálogo con formatos "laminado 250 g"): Whisper con audios cortos tiende a
# "repetir" un prompt largo tipo catálogo. Sin frases que el cliente diría textuales (evita falsos ecos).
PROMPT_DIALOGO = ("Caserita, verdulería de barrio en Chile. Paltitas maduritas, marraqueta y hallulla, choclitos, "
                  "zapallo, porotos verdes, culantro, quesito mantecoso o gauda, tallarines. Lo de siempre, pa' la cazuela.")


def initial_prompt() -> str:
    return os.environ.get("ASR_PROMPT", PROMPT_DIALOGO)


def _palabras(t: str) -> list[str]:
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", t)


def parece_eco(texto: str, prompt: str | None, n: int = 5) -> bool:
    """True si la transcripción contiene >= n palabras seguidas del prompt (alucinación por eco del prompt)."""
    if not prompt:
        return False
    tp, th = _palabras(prompt), _palabras(texto)
    if len(th) < n:
        return False
    ngr = {tuple(tp[i:i + n]) for i in range(len(tp) - n + 1)}
    return any(tuple(th[i:i + n]) in ngr for i in range(len(th) - n + 1))


def transcribir_archivo(ruta: str, prompt: str | None = "default", beam_size: int = 1) -> dict:
    """Transcribe un archivo. Si el resultado parece eco del prompt, reintenta sin prompt."""
    t0 = time.time()
    model = get_modelo()
    if prompt == "default":
        prompt = initial_prompt()

    def _run(pr):
        segs, info = model.transcribe(ruta, language="es", vad_filter=True,
                                      vad_parameters={"min_silence_duration_ms": 1500},
                                      initial_prompt=pr, beam_size=beam_size, condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segs).strip(), info

    texto, info = _run(prompt)
    eco = parece_eco(texto, prompt)
    if eco:
        texto, info = _run(None)
    return {"texto": texto, "ms": int((time.time() - t0) * 1000), "idioma": getattr(info, "language", "es"),
            "reintento_sin_prompt": eco}


def transcribir(audio: bytes, sufijo: str = ".webm") -> dict:
    with tempfile.NamedTemporaryFile(suffix=sufijo or ".webm", delete=False) as f:
        f.write(audio)
        ruta = f.name
    try:
        return transcribir_archivo(ruta)
    finally:
        try:
            os.unlink(ruta)
        except OSError:
            pass
