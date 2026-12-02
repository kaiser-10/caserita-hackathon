"""Cliente LLM con failover (Gemini -> Gemini fallback -> Groq) vía API compatible con OpenAI."""
from __future__ import annotations

import os
import time
from pathlib import Path

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai/"
GROQ_BASE = "https://api.groq.com/openai/v1"

_ROOT = Path(__file__).resolve().parent.parent

STATS: dict = {"llamadas": 0, "por_proveedor": {}, "fallos": {}}


class LLMError(Exception):
    pass


def cargar_env() -> None:
    """Carga apikey.env y .env. Línea suelta sin '=' -> GEMINI_API_KEY. El entorno ya definido tiene prioridad."""
    for nombre in ("apikey.env", ".env"):
        f = _ROOT / nombre
        if not f.exists():
            continue
        for linea in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            linea = linea.strip()
            if not linea or linea.startswith("#"):
                continue
            if "=" in linea:
                k, v = linea.split("=", 1)
                k = k.strip().removeprefix("export ").strip()
                v = v.strip().strip('"').strip("'")
            else:
                k, v = "GEMINI_API_KEY", linea.strip('"').strip("'")
            if k and v and not os.environ.get(k):
                os.environ[k] = v


_CLIENTES: dict = {}


def _proveedores() -> list[tuple[str, str, str, str]]:
    """[(nombre, base_url, modelo, nombre_var_key)] solo con key presente."""
    cargar_env()
    gm = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    gf = os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite")
    qm = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
    lista = [("gemini:" + gm, GEMINI_BASE, gm, "GEMINI_API_KEY"),
             ("gemini:" + gf, GEMINI_BASE, gf, "GEMINI_API_KEY"),
             ("groq:" + qm, GROQ_BASE, qm, "GROQ_API_KEY")]
    return [p for p in lista if os.environ.get(p[3])]


def _cliente(base: str, var: str):
    k = (base, var)
    if k not in _CLIENTES:
        import openai
        _CLIENTES[k] = openai.OpenAI(api_key=os.environ[var], base_url=base, timeout=20.0, max_retries=0)
    return _CLIENTES[k]


def _reintentable(e: Exception) -> bool:
    import openai
    if isinstance(e, (openai.APITimeoutError, openai.APIConnectionError)):
        return True
    if isinstance(e, openai.APIStatusError):
        return e.status_code in (429, 500, 502, 503, 504)
    return False


def _desc_error(e: Exception) -> str:
    """Descripción segura (sin cuerpo de la respuesta, que podría contener la key)."""
    code = getattr(e, "status_code", None)
    return f"{type(e).__name__}" + (f" {code}" if code else "")


def chat(messages: list[dict], tools: list[dict] | None = None, tool_choice: str | None = None,
         temperature: float = 0.2, timeout: float = 6.0):
    provs = _proveedores()
    if not provs:
        raise LLMError("No hay API keys configuradas (GEMINI_API_KEY / GROQ_API_KEY)")
    ultimo = ""
    for nombre, base, modelo, var in provs:
        kw: dict = {"model": modelo, "messages": messages, "temperature": temperature}
        if tools:
            kw["tools"] = tools
            if tool_choice:
                kw["tool_choice"] = tool_choice
        for intento in range(2):
            try:
                r = _cliente(base, var).with_options(timeout=timeout).chat.completions.create(**kw)
                msg = r.choices[0].message
                STATS["llamadas"] += 1
                STATS["por_proveedor"][nombre] = STATS["por_proveedor"].get(nombre, 0) + 1
                return msg, nombre
            except Exception as e:  # noqa: BLE001
                ultimo = f"{nombre}: {_desc_error(e)}"
                STATS["fallos"][nombre] = STATS["fallos"].get(nombre, 0) + 1
                # 429/503 (cuota o modelo saturado): pasar de inmediato al siguiente proveedor.
                # Timeout/conexión/5xx: un reintento rápido en el mismo.
                # Timeout: tampoco se reintenta el mismo modelo (en el demo la web espera máx. 12 s).
                import openai
                code = getattr(e, "status_code", None)
                if intento == 0 and isinstance(e, openai.APIConnectionError) and not isinstance(e, openai.APITimeoutError):
                    time.sleep(0.5)
                    continue
                break
    raise LLMError(f"Todos los proveedores fallaron (último: {ultimo})")


def recortar_historial(messages: list[dict], max_mensajes: int = 10) -> list[dict]:
    """System (posición 0, si existe) + últimos max_mensajes; nunca empieza con role=tool."""
    sistema = [m for m in messages[:1] if m.get("role") == "system"]
    resto = messages[len(sistema):]
    cola = resto[-max_mensajes:] if max_mensajes > 0 else []
    while cola and cola[0].get("role") == "tool":
        cola = cola[1:]
    # un assistant con tool_calls al inicio sin sus tool también se descarta si quedó huérfano
    while cola and cola[0].get("role") == "assistant" and cola[0].get("tool_calls") and \
            not (len(cola) > 1 and cola[1].get("role") == "tool"):
        cola = cola[1:]
    return sistema + cola
