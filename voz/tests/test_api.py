import time

import pytest
from fastapi.testclient import TestClient

from app import agent, asr, llm
from app.main import app

CLAVES = {"transcripcion", "respuesta_texto", "acciones", "productos_mostrar", "carro", "esperando", "ms"}


def _res():
    return {"respuesta_texto": "Listo, 1 kilo de papas.", "acciones": [{"tipo": "agregar"}],
            "productos_mostrar": [], "carro": {"items": [], "total": 0}, "esperando": None,
            "debug": {"tool_calls": [{"nombre": "agregar_al_carro"}], "proveedor": "mock"}}


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    j = r.json()
    assert j["ok"] is True and isinstance(j["proveedores"], list) and "asr_cargado" in j
    assert "key" not in r.text.lower()


def test_text_turn_ok_y_carro(client, monkeypatch):
    visto = {}

    def fake(sid, texto, carro_web=None):
        visto.update(sid=sid, texto=texto, carro=carro_web)
        return _res()
    monkeypatch.setattr(agent, "turno", fake)
    carro = [{"id": "papa", "cantidad": 1, "nota": None}]
    r = client.post("/text/turn", json={"session_id": "a", "texto": "dos kilos de papas", "carro": carro})
    assert r.status_code == 200
    j = r.json()
    assert CLAVES <= set(j) and "debug" not in j
    assert j["transcripcion"] == "dos kilos de papas"
    assert visto["carro"] == carro and visto["sid"] == "a"
    assert set(j["ms"]) == {"asr", "agente", "total"}
    assert "debug" in client.post("/text/turn?debug=1", json={"session_id": "a", "texto": "x"}).json()


def test_texto_vacio(client):
    assert client.post("/text/turn", json={"session_id": "a", "texto": "  "}).status_code == 400


def test_llm_error_503(client, monkeypatch):
    def fake(*a, **k):
        raise llm.LLMError("x")
    monkeypatch.setattr(agent, "turno", fake)
    r = client.post("/text/turn", json={"session_id": "a", "texto": "hola"})
    assert r.status_code == 503 and r.json() == {"error": "llm_no_disponible"}


def test_error_interno_500(client, monkeypatch):
    def fake(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(agent, "turno", fake)
    r = client.post("/text/turn", json={"session_id": "a", "texto": "hola"})
    assert r.status_code == 500 and r.json() == {"error": "interno"}


def test_timeout_504(client, monkeypatch):
    monkeypatch.setenv("TURNO_TIMEOUT_S", "0.1")

    def lento(*a, **k):
        time.sleep(0.5)
        return _res()
    monkeypatch.setattr(agent, "turno", lento)
    r = client.post("/text/turn", json={"session_id": "a", "texto": "hola"})
    assert r.status_code == 504 and r.json() == {"error": "timeout"}


def test_reset(client, monkeypatch):
    llamado = []
    monkeypatch.setattr(agent, "reset", lambda sid: llamado.append(sid))
    r = client.post("/reset", json={"session_id": "zz"})
    assert r.status_code == 200 and r.json() == {"ok": True} and llamado == ["zz"]


def test_voice_ok(client, monkeypatch):
    monkeypatch.setattr(asr, "transcribir", lambda b, s=".webm": {"texto": "un kilo de papas", "ms": 321, "idioma": "es"})
    monkeypatch.setattr(agent, "turno", lambda sid, t, carro_web=None: _res())
    r = client.post("/voice/turn", files={"audio": ("turno.webm", b"abc", "audio/webm")},
                    data={"session_id": "v", "carro": "[]"})
    assert r.status_code == 200
    j = r.json()
    assert CLAVES <= set(j) and j["transcripcion"] == "un kilo de papas" and j["ms"]["asr"] == 321


def test_voice_vacio(client, monkeypatch):
    monkeypatch.setattr(asr, "transcribir", lambda b, s=".webm": {"texto": "", "ms": 50, "idioma": "es"})

    def no_debe(*a, **k):
        raise AssertionError("no debe llamar al agente")
    monkeypatch.setattr(agent, "turno", no_debe)
    r = client.post("/voice/turn", files={"audio": ("turno.webm", b"abc", "audio/webm")}, data={"session_id": "v2"})
    assert r.status_code == 200
    j = r.json()
    assert j["respuesta_texto"].startswith("No le escuché") and j["acciones"] == [] and CLAVES <= set(j)


def test_limite_de_turnos_por_minuto(monkeypatch):
    from fastapi.testclient import TestClient
    import app.main as m
    monkeypatch.setenv("RATE_MAX_POR_MIN", "2")
    m._TURNOS_RECIENTES.clear()
    monkeypatch.setattr(m.agent, "turno", lambda sid, texto, carro_web=None: {
        "respuesta_texto": "ok", "acciones": [], "productos_mostrar": [], "carro": {"items": [], "total": 0},
        "esperando": None, "debug": {}})
    c = TestClient(m.app)
    codigos = [c.post("/text/turn", json={"session_id": "r", "texto": "hola"}).status_code for _ in range(3)]
    m._TURNOS_RECIENTES.clear()
    assert codigos == [200, 200, 429]
