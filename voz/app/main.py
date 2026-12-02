"""API FastAPI de Caserita: /text/turn, /voice/turn, /reset, /health."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import agent, asr, llm
from app.search import get_buscador

log = logging.getLogger("caserita")
if not log.handlers:
    logging.basicConfig(level=logging.INFO)

ROOT = Path(__file__).resolve().parent.parent
NO_ENTENDI = "No le escuché bien. ¿Me lo puede repetir?"

_LOCKS: dict[str, asyncio.Lock] = {}


def _timeout() -> float:
    try:
        return float(os.environ.get("TURNO_TIMEOUT_S", "15"))
    except ValueError:
        return 15.0


@asynccontextmanager
async def lifespan(app: FastAPI):
    llm.cargar_env()
    get_buscador()
    if os.environ.get("PRELOAD_ASR") == "1":
        await run_in_threadpool(asr.get_modelo)
    yield


app = FastAPI(title="Caserita voz", lifespan=lifespan)

# Límite global de turnos por minuto: el servicio puede quedar expuesto por un túnel público durante el demo
# y cada turno gasta cuota gratis de Gemini.
_TURNOS_RECIENTES: list[float] = []


def _max_por_min() -> int:
    try:
        return int(os.environ.get("RATE_MAX_POR_MIN", "40"))
    except ValueError:
        return 40


@app.middleware("http")
async def limite_y_red_privada(request: Request, call_next):
    if request.method == "POST" and request.url.path in ("/text/turn", "/voice/turn"):
        ahora = time.time()
        while _TURNOS_RECIENTES and ahora - _TURNOS_RECIENTES[0] > 60:
            _TURNOS_RECIENTES.pop(0)
        if len(_TURNOS_RECIENTES) >= _max_por_min():
            return JSONResponse({"error": "demasiadas_solicitudes"}, status_code=429,
                                headers={"Access-Control-Allow-Origin": "*"})
        _TURNOS_RECIENTES.append(ahora)
    resp = await call_next(request)
    # Chrome (Private/Local Network Access): permite que una página pública https llame a localhost.
    resp.headers["Access-Control-Allow-Private-Network"] = "true"
    return resp


app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
(ROOT / "static").mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")


@app.get("/")
def raiz():
    return RedirectResponse("/static/test.html")


@app.get("/health")
def health():
    return {"ok": True, "proveedores": [p[0] for p in llm._proveedores()], "asr_cargado": asr.modelo_cargado()}


def _err(status: int, codigo: str) -> JSONResponse:
    return JSONResponse({"error": codigo}, status_code=status)


async def _ejecutar_turno(session_id: str, texto: str, carro, ms_asr: int, transcripcion: str, debug: bool):
    t0 = time.time()
    lock = _LOCKS.setdefault(session_id, asyncio.Lock())
    async with lock:
        t1 = time.time()
        try:
            res = await asyncio.wait_for(
                run_in_threadpool(agent.turno, session_id, texto, carro_web=carro), timeout=_timeout())
        except asyncio.TimeoutError:
            log.warning("turno session=%s timeout", session_id)
            return _err(504, "timeout")
        except llm.LLMError:
            log.warning("turno session=%s llm_no_disponible", session_id)
            return _err(503, "llm_no_disponible")
        except Exception:
            log.exception("turno session=%s error interno", session_id)
            return _err(500, "interno")
        ms_agente = int((time.time() - t1) * 1000)
    dbg = res.get("debug") or {}
    log.info("turno session=%s ms=%d tools=%s proveedor=%s", session_id, ms_agente,
             [c.get("nombre") for c in dbg.get("tool_calls", [])], dbg.get("proveedor"))
    out = {
        "transcripcion": transcripcion,
        "respuesta_texto": res.get("respuesta_texto", ""),
        "acciones": res.get("acciones", []),
        "productos_mostrar": res.get("productos_mostrar", []),
        "carro": res.get("carro", {"items": [], "total": 0}),
        "esperando": res.get("esperando"),
        "ms": {"asr": ms_asr, "agente": ms_agente, "total": ms_asr + int((time.time() - t0) * 1000)},
    }
    if debug:
        out["debug"] = dbg
    return out


def _carro_ok(c):
    return c if isinstance(c, list) else None


@app.post("/text/turn")
async def text_turn(request: Request, debug: int = 0):
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError
    except Exception:
        return _err(400, "json_invalido")
    texto = (body.get("texto") or "").strip() if isinstance(body.get("texto"), str) else ""
    if not texto:
        return _err(400, "texto_vacio")
    sid = str(body.get("session_id") or "default")
    return await _ejecutar_turno(sid, texto, _carro_ok(body.get("carro")), 0, texto, bool(debug))


@app.post("/voice/turn")
async def voice_turn(audio: UploadFile = File(...), session_id: str = Form("default"),
                     carro: str | None = Form(None), debug: int = 0):
    carro_l = None
    if carro:
        try:
            carro_l = _carro_ok(json.loads(carro))
        except ValueError:
            return _err(400, "carro_invalido")
    data = await audio.read()
    if not data:
        return _err(400, "audio_vacio")
    sufijo = Path(audio.filename or "turno.webm").suffix or ".webm"
    try:
        r = await run_in_threadpool(asr.transcribir, data, sufijo)
    except Exception:
        log.exception("asr error")
        return _err(500, "interno")
    texto = (r.get("texto") or "").strip()
    ms_asr = int(r.get("ms", 0))
    if not texto:
        return {"transcripcion": "", "respuesta_texto": NO_ENTENDI, "acciones": [], "productos_mostrar": [],
                "carro": agent._carro_estado(session_id), "esperando": agent._ESPERANDO.get(session_id),
                "ms": {"asr": ms_asr, "agente": 0, "total": ms_asr}}
    return await _ejecutar_turno(session_id, texto, carro_l, ms_asr, texto, bool(debug))


@app.post("/reset")
async def reset(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    sid = str((body or {}).get("session_id") or "default")
    agent.reset(sid)
    return {"ok": True}
