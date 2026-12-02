"""Tests del detector de eco del initial_prompt (sin cargar Whisper)."""
from app import asr

PROMPT_LISTADO = "Pedido de verdulería en Chile: Queso mantecoso en trozo, Queso mantecoso laminado 250 g, Queso chanco laminado 250 g"


def test_eco_de_listado_se_detecta():
    # Caso real: "Y un quesito" transcrito como el listado del prompt
    assert asr.parece_eco("Queso, queso mantecoso en trozo, queso mantecoso laminado 25", PROMPT_LISTADO)


def test_frase_real_no_es_eco():
    p = asr.initial_prompt()
    assert not asr.parece_eco("Hola, quiero lo de siempre no más", p)
    assert not asr.parece_eco("Quiero unas paltitas maduritas pa' hoy", p)
    assert not asr.parece_eco("Un kilo de tomates no tan maduros pa' mañana", p)


def test_sin_prompt_nunca_es_eco():
    assert not asr.parece_eco("cualquier cosa larga de varias palabras aquí", None)


def test_prompt_por_defecto_es_corto_y_sin_formatos():
    p = asr.initial_prompt()
    assert len(p) < 300
    assert "250" not in p and "—" not in p
