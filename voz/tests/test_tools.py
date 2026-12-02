"""Tests de app/tools.py según specs/FASE2_tools.md.

No llama a buscar_productos (carga el modelo de búsqueda).
Precios y rangos de data/catalogo.json y data/negocio.json.
"""
import json
import uuid
from pathlib import Path

import pytest

from app import tools

RAIZ = Path(__file__).resolve().parents[1]
CATALOGO = {
    p["id"]: p
    for p in json.loads((RAIZ / "data" / "catalogo.json").read_text(encoding="utf-8"))
}

CLAVES_RETORNO = {"ok", "codigo", "mensaje", "pregunta", "datos", "acciones"}
CODIGOS_TABLA = {
    "OK", "PRODUCTO_NO_EXISTE", "FALTA_CANTIDAD", "PROPONER_CANTIDAD",
    "CANTIDAD_INVALIDA", "CONFIRMAR_CONVERSION", "CONFIRMAR_CANTIDAD",
    "SIN_STOCK", "NO_ESTA_EN_CARRO", "CARRO_VACIO", "RESUMEN_REQUERIDO",
    "PROPUESTA", "CONFIRMADO", "PENDIENTE_APROBACION",
}
NOMBRES_TOOLS = {
    "buscar_productos", "agregar_al_carro", "quitar_del_carro", "ver_carro",
    "lo_de_siempre", "agregar_receta", "confirmar_pedido", "alerta_fraude",
}


@pytest.fixture
def sid():
    """Session id único por test; el carro se resetea antes y después."""
    s = f"test-{uuid.uuid4().hex}"
    tools.reset_sesion(s)
    yield s
    tools.reset_sesion(s)


def items_carro(sid):
    return tools.ver_carro(sid)["datos"]["items"]


def linea(sid, id_producto):
    for it in items_carro(sid):
        if it["id"] == id_producto:
            return it
    return None


# ---------------------------------------------------------------------------
# Formato común de retorno
# ---------------------------------------------------------------------------

def _llamadas_variadas(sid):
    return [
        tools.agregar_al_carro(sid, "papa", 1),
        tools.agregar_al_carro(sid, "papa"),
        tools.agregar_al_carro(sid, "cilantro"),
        tools.agregar_al_carro(sid, "leche", 1.5),
        tools.agregar_al_carro(sid, "no_existe", 1),
        tools.quitar_del_carro(sid, "papa"),
        tools.ver_carro(sid),
        tools.confirmar_pedido(sid, cliente_confirmo=True),
    ]


def test_formato_comun_todas_las_respuestas_tienen_las_claves(sid):
    for r in _llamadas_variadas(sid):
        assert set(r.keys()) >= CLAVES_RETORNO
        assert isinstance(r["ok"], bool)
        assert isinstance(r["codigo"], str)
        assert isinstance(r["mensaje"], str)
        assert r["pregunta"] is None or isinstance(r["pregunta"], str)
        assert isinstance(r["datos"], dict)
        assert isinstance(r["acciones"], list)


def test_formato_comun_sin_cambios_no_hay_acciones(sid):
    assert tools.agregar_al_carro(sid, "no_existe", 1)["acciones"] == []
    assert tools.agregar_al_carro(sid, "cilantro")["acciones"] == []


# ---------------------------------------------------------------------------
# agregar_al_carro: caso feliz y formato de acciones
# ---------------------------------------------------------------------------

def test_agregar_papa_1kg_ok_y_accion_exacta(sid):
    r = tools.agregar_al_carro(sid, "papa", 1)
    assert r["codigo"] == "OK"
    assert r["ok"] is True
    assert len(r["acciones"]) == 1
    a = r["acciones"][0]
    assert a["tipo"] == "agregar"
    assert a["id"] == "papa"
    assert a["cantidad"] == pytest.approx(1)
    assert set(a.keys()) == {"tipo", "id", "cantidad"}


def test_agregar_datos_linea_y_carro(sid):
    r = tools.agregar_al_carro(sid, "papa", 1)
    ln = r["datos"]["linea"]
    assert ln["id"] == "papa"
    assert ln["nombre"] == "Papas"
    assert ln["cantidad"] == pytest.approx(1)
    assert ln["precio"] == CATALOGO["papa"]["precio"] == 1290
    assert ln["subtotal"] == 1290
    assert ln["nota"] is None
    assert r["datos"]["carro"]["total"] == 1290


def test_agregar_suma_a_lo_existente(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    r = tools.agregar_al_carro(sid, "papa", 2)
    assert r["codigo"] == "OK"
    # la web FIJA la cantidad con "agregar": se envía el total del ítem
    assert r["acciones"] == [{"tipo": "agregar", "id": "papa", "cantidad": pytest.approx(3)}]
    assert linea(sid, "papa")["cantidad"] == pytest.approx(3)


def test_agregar_unidad_kilos_normaliza_a_kg(sid):
    r = tools.agregar_al_carro(sid, "papa", 2, unidad="kilos")
    assert r["codigo"] == "OK"
    assert r["acciones"][0]["cantidad"] == pytest.approx(2)


def test_agregar_gramos_se_convierte_a_kilos_sin_confirmar(sid):
    r = tools.agregar_al_carro(sid, "papa", 500, unidad="g")
    assert r["codigo"] == "OK"
    assert r["acciones"][0]["cantidad"] == pytest.approx(0.5)
    assert linea(sid, "papa")["cantidad"] == pytest.approx(0.5)


def test_agregar_cantidad_en_kg_se_redondea_a_005(sid):
    r = tools.agregar_al_carro(sid, "papa", 0.33)
    assert r["codigo"] == "OK"
    assert r["acciones"][0]["cantidad"] == pytest.approx(0.35)


def test_agregar_nota_se_guarda_y_va_en_la_accion(sid):
    r = tools.agregar_al_carro(sid, "palta", 0.6, unidad="kg", nota="maduras")
    assert r["codigo"] == "OK"
    a = r["acciones"][0]
    assert a["tipo"] == "agregar"
    assert a["id"] == "palta"
    assert a["cantidad"] == pytest.approx(0.6)
    assert a["nota"] == "maduras"
    assert linea(sid, "palta")["nota"] == "maduras"


def test_agregar_reemplazar_devuelve_agregar_con_total(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    r = tools.agregar_al_carro(sid, "papa", 3, reemplazar=True)
    assert r["codigo"] == "OK"
    assert r["acciones"] == [{"tipo": "agregar", "id": "papa", "cantidad": pytest.approx(3)}]
    assert linea(sid, "papa")["cantidad"] == pytest.approx(3)


# ---------------------------------------------------------------------------
# agregar_al_carro: PRODUCTO_NO_EXISTE, SIN_STOCK, FALTA_CANTIDAD, PROPONER_CANTIDAD
# ---------------------------------------------------------------------------

def test_producto_no_existe(sid):
    r = tools.agregar_al_carro(sid, "producto_inventado", 1)
    assert r["codigo"] == "PRODUCTO_NO_EXISTE"
    assert r["ok"] is False
    assert r["acciones"] == []
    assert items_carro(sid) == []


def test_sin_stock_cilantro_ofrece_perejil(sid):
    r = tools.agregar_al_carro(sid, "cilantro", 1)
    assert r["codigo"] == "SIN_STOCK"
    assert r["ok"] is False
    assert r["acciones"] == []
    sust = r["datos"]["sustituto"]
    assert sust["id"] == "perejil"
    assert sust["precio"] == CATALOGO["perejil"]["precio"] == 500
    assert sust["unidad_venta"] == "atado"
    assert r["pregunta"] is not None
    assert "perejil" in r["pregunta"].lower()
    assert "$500" in r["pregunta"]
    assert items_carro(sid) == []


def test_sin_stock_tiene_prioridad_sobre_falta_cantidad(sid):
    r = tools.agregar_al_carro(sid, "cilantro")
    assert r["codigo"] == "SIN_STOCK"


def test_falta_cantidad_papa_pregunta_kilos(sid):
    r = tools.agregar_al_carro(sid, "papa")
    assert r["codigo"] == "FALTA_CANTIDAD"
    assert r["ok"] is False
    assert r["acciones"] == []
    assert r["pregunta"] is not None
    assert "kilos" in r["pregunta"].lower()


def test_falta_cantidad_choclo_pregunta_unidades(sid):
    r = tools.agregar_al_carro(sid, "choclo")
    assert r["codigo"] == "FALTA_CANTIDAD"
    assert "unidades" in r["pregunta"].lower()


def test_falta_cantidad_queso_laminado_pregunta_paquetes(sid):
    r = tools.agregar_al_carro(sid, "queso_gauda_lam")
    assert r["codigo"] == "FALTA_CANTIDAD"
    assert "paquetes" in r["pregunta"].lower()


def test_falta_cantidad_unidades_en_producto_por_kg_sin_peso_aprox(sid):
    # zapallo no tiene peso_aprox_unidad_kg: no se puede convertir unidades
    r = tools.agregar_al_carro(sid, "zapallo", 2, unidad="unidades")
    assert r["codigo"] == "FALTA_CANTIDAD"
    assert "kilos" in r["pregunta"].lower()
    assert items_carro(sid) == []


def test_proponer_cantidad_queso_trozo_sin_cantidad(sid):
    r = tools.agregar_al_carro(sid, "queso_gauda_trozo")
    assert r["codigo"] == "PROPONER_CANTIDAD"
    assert r["ok"] is False
    assert r["acciones"] == []
    prop = r["datos"]["propuesta"]
    assert prop["id"] == "queso_gauda_trozo"
    assert prop["cantidad"] == pytest.approx(0.25)
    assert prop["unidad"] == "kg"
    assert prop["subtotal"] == 2498  # round(9990 * 0.25)
    assert "2.498" in r["pregunta"]


def test_proponer_cantidad_aceptada_y_agregada(sid):
    tools.agregar_al_carro(sid, "queso_gauda_trozo")
    r = tools.agregar_al_carro(sid, "queso_gauda_trozo", 0.25)
    assert r["codigo"] == "OK"
    assert r["acciones"] == [{"tipo": "agregar", "id": "queso_gauda_trozo", "cantidad": pytest.approx(0.25)}]


# ---------------------------------------------------------------------------
# agregar_al_carro: conversión de unidades (paltas)
# ---------------------------------------------------------------------------

def test_palta_unidades_propone_conversion_a_kg(sid):
    r = tools.agregar_al_carro(sid, "palta", 3, unidad="unidades")
    assert r["codigo"] == "CONFIRMAR_CONVERSION"
    assert r["ok"] is False
    assert r["acciones"] == []
    prop = r["datos"]["propuesta"]
    assert prop["id"] == "palta"
    assert prop["cantidad"] == pytest.approx(0.6)
    assert prop["unidad"] == "kg"
    assert prop["subtotal"] == 2394  # round(3990 * 0.6)
    assert "2.394" in r["pregunta"]
    assert items_carro(sid) == []


def test_palta_conversion_confirmada_agrega_en_kg(sid):
    r = tools.agregar_al_carro(sid, "palta", 0.6, unidad="kg", confirmado=True)
    assert r["codigo"] == "OK"
    assert r["acciones"] == [{"tipo": "agregar", "id": "palta", "cantidad": pytest.approx(0.6)}]
    assert linea(sid, "palta")["subtotal"] == 2394


def test_palta_unidades_confirmado_true_convierte_y_agrega(sid):
    tools.agregar_al_carro(sid, "palta", 3, unidad="unidades")  # propuesta
    r = tools.agregar_al_carro(sid, "palta", 3, unidad="unidades", confirmado=True)
    assert r["codigo"] == "OK"
    assert r["acciones"][0]["cantidad"] == pytest.approx(0.6)


def test_palta_conversion_flujo_completo_dos_pasos(sid):
    propuesta = tools.agregar_al_carro(sid, "palta", 3, unidad="unidades")
    assert propuesta["codigo"] == "CONFIRMAR_CONVERSION"
    assert items_carro(sid) == []
    final = tools.agregar_al_carro(
        sid, "palta", propuesta["datos"]["propuesta"]["cantidad"],
        unidad="kg", confirmado=True,
    )
    assert final["codigo"] == "OK"
    assert linea(sid, "palta")["cantidad"] == pytest.approx(0.6)


# ---------------------------------------------------------------------------
# agregar_al_carro: CANTIDAD_INVALIDA
# ---------------------------------------------------------------------------

def test_decimal_en_producto_sin_decimales_es_invalido(sid):
    r = tools.agregar_al_carro(sid, "leche", 1.5)
    assert r["codigo"] == "CANTIDAD_INVALIDA"
    assert r["ok"] is False
    assert r["acciones"] == []
    assert items_carro(sid) == []


@pytest.mark.parametrize("cantidad", [0, -1])
def test_cantidad_menor_o_igual_a_cero_es_invalida(sid, cantidad):
    r = tools.agregar_al_carro(sid, "papa", cantidad)
    assert r["codigo"] == "CANTIDAD_INVALIDA"
    assert r["acciones"] == []


def test_kg_en_producto_que_no_es_por_kg_es_invalido(sid):
    r = tools.agregar_al_carro(sid, "choclo", 1, unidad="kg")
    assert r["codigo"] == "CANTIDAD_INVALIDA"
    assert r["pregunta"] is not None
    assert "unidades" in r["pregunta"].lower()


def test_leche_entero_valido(sid):
    r = tools.agregar_al_carro(sid, "leche", 2)
    assert r["codigo"] == "OK"
    assert linea(sid, "leche")["subtotal"] == 2380


# ---------------------------------------------------------------------------
# agregar_al_carro: CONFIRMAR_CANTIDAD (fuera de rango_normal)
# ---------------------------------------------------------------------------

def test_fuera_de_rango_pide_confirmacion(sid):
    r = tools.agregar_al_carro(sid, "papa", 20)
    assert r["codigo"] == "CONFIRMAR_CANTIDAD"
    assert r["ok"] is False
    assert r["acciones"] == []
    assert r["pregunta"] is not None
    assert items_carro(sid) == []


def test_fuera_de_rango_confirmado_agrega(sid):
    tools.agregar_al_carro(sid, "papa", 20)  # CONFIRMAR_CANTIDAD
    r = tools.agregar_al_carro(sid, "papa", 20, confirmado=True)
    assert r["codigo"] == "OK"
    assert r["acciones"] == [{"tipo": "agregar", "id": "papa", "cantidad": pytest.approx(20)}]
    assert linea(sid, "papa")["subtotal"] == 25800  # 20 * 1290


# ---------------------------------------------------------------------------
# quitar_del_carro
# ---------------------------------------------------------------------------

def test_quitar_no_esta_en_carro(sid):
    r = tools.quitar_del_carro(sid, "papa")
    assert r["codigo"] == "NO_ESTA_EN_CARRO"
    assert r["ok"] is False
    assert r["acciones"] == []


def test_quitar_completo_sin_cantidad(sid):
    tools.agregar_al_carro(sid, "papa", 2)
    r = tools.quitar_del_carro(sid, "papa")
    assert r["codigo"] == "OK"
    assert r["ok"] is True
    assert r["acciones"][0]["tipo"] == "quitar"
    assert r["acciones"][0]["id"] == "papa"
    assert linea(sid, "papa") is None


def test_quitar_con_cantidad_mayor_o_igual_quita_completo(sid):
    tools.agregar_al_carro(sid, "papa", 2)
    r = tools.quitar_del_carro(sid, "papa", 5)
    assert r["codigo"] == "OK"
    assert r["acciones"][0]["tipo"] == "quitar"
    assert r["acciones"][0]["id"] == "papa"
    assert linea(sid, "papa") is None


def test_quitar_parcial_reduce_cantidad(sid):
    tools.agregar_al_carro(sid, "papa", 2)
    r = tools.quitar_del_carro(sid, "papa", 0.5)
    assert r["codigo"] == "OK"
    assert r["acciones"] == [{"tipo": "cantidad", "id": "papa", "cantidad": pytest.approx(1.5)}]
    assert linea(sid, "papa")["cantidad"] == pytest.approx(1.5)


def test_cambiar_cantidad_es_quitar_y_luego_agregar(sid):
    tools.agregar_al_carro(sid, "papa", 2)
    quitar = tools.quitar_del_carro(sid, "papa")
    agregar = tools.agregar_al_carro(sid, "papa", 4)
    assert quitar["acciones"][0]["tipo"] == "quitar"
    assert agregar["acciones"][0]["tipo"] == "agregar"
    assert linea(sid, "papa")["cantidad"] == pytest.approx(4)


# ---------------------------------------------------------------------------
# ver_carro
# ---------------------------------------------------------------------------

def test_ver_carro_vacio(sid):
    r = tools.ver_carro(sid)
    assert r["codigo"] == "OK"
    assert r["ok"] is True
    assert r["datos"]["items"] == []
    assert r["datos"]["total"] == 0
    assert r["datos"]["requiere_aprobacion"] is False
    assert r["acciones"] == [{"tipo": "ver_carro"}]


def test_ver_carro_total_y_resumen_hablado(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    tools.agregar_al_carro(sid, "leche", 2)
    r = tools.ver_carro(sid)
    assert r["datos"]["total"] == 3670  # 1290 + 2380
    assert isinstance(r["datos"]["total"], int)
    assert len(r["datos"]["items"]) == 2
    assert "$3.670" in r["mensaje"]
    assert r["acciones"] == [{"tipo": "ver_carro"}]


def test_ver_carro_requiere_aprobacion_false_bajo_umbral(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    assert tools.ver_carro(sid)["datos"]["requiere_aprobacion"] is False


# ---------------------------------------------------------------------------
# confirmar_pedido
# ---------------------------------------------------------------------------

def test_confirmar_carro_vacio(sid):
    r = tools.confirmar_pedido(sid, cliente_confirmo=True)
    assert r["codigo"] == "CARRO_VACIO"
    assert r["ok"] is False
    assert r["acciones"] == []


def test_confirmar_sin_resumen_pide_resumen(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    r = tools.confirmar_pedido(sid, cliente_confirmo=True)
    assert r["codigo"] == "RESUMEN_REQUERIDO"
    assert r["ok"] is False
    assert r["acciones"] == [{"tipo": "ver_carro"}]
    assert r["pregunta"] is not None
    assert "confirm" in r["pregunta"].lower()
    assert r["datos"]["total"] == 1290


def test_confirmar_sin_confirmacion_explicita_devuelve_resumen(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    r = tools.confirmar_pedido(sid, cliente_confirmo=False)
    assert r["codigo"] == "RESUMEN_REQUERIDO"
    assert r["acciones"] == [{"tipo": "ver_carro"}]  # decisión: mostrar el carro al leer el resumen
    assert r["datos"]["total"] == 1290


def test_confirmar_flujo_de_dos_pasos(sid):
    tools.agregar_al_carro(sid, "papa", 1)

    paso1 = tools.confirmar_pedido(sid, cliente_confirmo=False)
    assert paso1["codigo"] == "RESUMEN_REQUERIDO"

    paso2 = tools.confirmar_pedido(sid, cliente_confirmo=True)
    assert paso2["codigo"] == "CONFIRMADO"
    assert paso2["ok"] is True
    assert paso2["acciones"] == [
        {"tipo": "confirmar", "estado": "confirmado", "total": 1290}
    ]
    assert "10 y 12" in paso2["mensaje"]


def test_confirmar_con_resumen_previo_confirma_directo(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    tools.ver_carro(sid)
    r = tools.confirmar_pedido(sid, cliente_confirmo=True)
    assert r["codigo"] == "CONFIRMADO"
    assert r["acciones"][0]["estado"] == "confirmado"
    assert r["acciones"][0]["total"] == 1290


def test_cambio_de_carro_despues_del_resumen_vuelve_a_exigir_resumen(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    tools.ver_carro(sid)
    tools.agregar_al_carro(sid, "leche", 1)
    r = tools.confirmar_pedido(sid, cliente_confirmo=True)
    assert r["codigo"] == "RESUMEN_REQUERIDO"
    assert r["acciones"] == [{"tipo": "ver_carro"}]  # decisión: mostrar el carro al leer el resumen


def test_quitar_despues_del_resumen_vuelve_a_exigir_resumen(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    tools.ver_carro(sid)
    tools.quitar_del_carro(sid, "papa")
    tools.agregar_al_carro(sid, "papa", 1)
    r = tools.confirmar_pedido(sid, cliente_confirmo=True)
    assert r["codigo"] == "RESUMEN_REQUERIDO"


def test_pedido_mayor_a_40000_queda_pendiente_aprobacion(sid):
    r_add = tools.agregar_al_carro(sid, "queso_mantecoso_trozo", 5, unidad="kg", confirmado=True)
    assert r_add["codigo"] == "OK"

    # Sin resumen leído, aunque confirme, pide resumen primero
    assert tools.confirmar_pedido(sid, cliente_confirmo=True)["codigo"] == "RESUMEN_REQUERIDO"

    resumen = tools.ver_carro(sid)
    assert resumen["datos"]["total"] == 52450  # 10490 * 5
    assert resumen["datos"]["requiere_aprobacion"] is True

    r = tools.confirmar_pedido(sid, cliente_confirmo=True)
    assert r["codigo"] == "PENDIENTE_APROBACION"
    assert r["acciones"] == [
        {"tipo": "confirmar", "estado": "pendiente_aprobacion", "total": 52450}
    ]
    assert tools.get_sesion(sid).estado == "pendiente_aprobacion"
    assert "Carolina" in r["mensaje"]


def test_pedido_mayor_a_40000_pregunta_menciona_aprobacion_de_carolina(sid):
    tools.agregar_al_carro(sid, "queso_mantecoso_trozo", 5, unidad="kg", confirmado=True)
    r = tools.confirmar_pedido(sid, cliente_confirmo=False)
    assert r["codigo"] == "RESUMEN_REQUERIDO"
    assert "Carolina" in r["pregunta"]
    assert "40.000" in r["pregunta"]


def test_confirmado_cambia_estado_de_sesion(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    tools.confirmar_pedido(sid, cliente_confirmo=True)
    tools.confirmar_pedido(sid, cliente_confirmo=True)
    assert tools.get_sesion(sid).estado == "confirmado"


# ---------------------------------------------------------------------------
# lo_de_siempre
# ---------------------------------------------------------------------------

LO_DE_SIEMPRE_IDS = {"marraqueta", "leche", "tomate", "platano", "palta", "te"}


def test_lo_de_siempre_sin_agregar_es_propuesta_sin_acciones(sid):
    r = tools.lo_de_siempre(sid, agregar=False)
    assert r["codigo"] == "PROPUESTA"
    assert r["ok"] is False
    assert r["acciones"] == []
    assert r["pregunta"] is not None
    assert "agrego" in r["pregunta"]
    items = r["datos"]["items"]
    assert {it["id"] for it in items} == LO_DE_SIEMPRE_IDS
    for it in items:
        assert "subtotal" in it
    assert r["datos"]["total"] == 11490
    # No toca el carro
    assert items_carro(sid) == []


def test_lo_de_siempre_por_defecto_no_agrega(sid):
    r = tools.lo_de_siempre(sid)
    assert r["codigo"] == "PROPUESTA"
    assert r["acciones"] == []


def test_lo_de_siempre_agregar_true_genera_6_acciones_agregar(sid):
    tools.lo_de_siempre(sid)  # propuesta
    r = tools.lo_de_siempre(sid, agregar=True)
    assert r["codigo"] == "OK"
    assert r["ok"] is True
    assert len(r["acciones"]) == 6
    assert all(a["tipo"] == "agregar" for a in r["acciones"])
    assert {a["id"] for a in r["acciones"]} == LO_DE_SIEMPRE_IDS
    por_id = {a["id"]: a["cantidad"] for a in r["acciones"]}
    assert por_id["marraqueta"] == pytest.approx(0.5)
    assert por_id["leche"] == pytest.approx(2)
    assert por_id["te"] == pytest.approx(1)
    assert len(items_carro(sid)) == 6
    assert tools.ver_carro(sid)["datos"]["total"] == 11490


def test_lo_de_siempre_agregar_true_despues_propuesta_no_duplica(sid):
    tools.lo_de_siempre(sid, agregar=False)
    tools.lo_de_siempre(sid, agregar=True)
    assert len(items_carro(sid)) == 6


# ---------------------------------------------------------------------------
# agregar_receta
# ---------------------------------------------------------------------------

CAZUELA_TOTAL = 4975  # zapallo .5 + choclo 2 + poroto .5 + zanahoria .5 + papa 1


def test_receta_cazuela_sin_agregar_es_propuesta(sid):
    r = tools.agregar_receta(sid, "cazuela", agregar=False)
    assert r["codigo"] == "PROPUESTA"
    assert r["ok"] is False
    assert r["acciones"] == []
    assert r["datos"]["pregunta_final"] == "¿La carne ya la tiene?"
    assert r["datos"]["total"] == CAZUELA_TOTAL
    assert items_carro(sid) == []


def test_receta_mayuscula_funciona(sid):
    r = tools.agregar_receta(sid, "Cazuela", agregar=False)
    assert r["codigo"] == "PROPUESTA"
    assert r["datos"]["pregunta_final"] == "¿La carne ya la tiene?"


def test_receta_agregar_true_genera_acciones_y_pregunta_final(sid):
    tools.agregar_receta(sid, "cazuela")  # propuesta
    r = tools.agregar_receta(sid, "cazuela", agregar=True)
    assert r["codigo"] == "OK"
    assert r["ok"] is True
    assert len(r["acciones"]) == 5
    assert all(a["tipo"] == "agregar" for a in r["acciones"])
    assert {a["id"] for a in r["acciones"]} == {
        "zapallo", "choclo", "poroto_verde", "zanahoria", "papa"
    }
    assert r["pregunta"] == "¿La carne ya la tiene?"
    assert tools.ver_carro(sid)["datos"]["total"] == CAZUELA_TOTAL


def test_receta_ensalada_pregunta_final_propia(sid):
    r = tools.agregar_receta(sid, "ensalada", agregar=False)
    assert r["codigo"] == "PROPUESTA"
    assert r["datos"]["pregunta_final"] == "¿Le agrego un limón también?"


def test_receta_inexistente(sid):
    r = tools.agregar_receta(sid, "sopa_inventada", agregar=True)
    assert r["codigo"] == "PRODUCTO_NO_EXISTE"
    assert r["ok"] is False
    assert r["acciones"] == []
    texto = (r["mensaje"] + " " + json.dumps(r["datos"], ensure_ascii=False)).lower()
    assert "cazuela" in texto
    assert "ensalada" in texto
    assert items_carro(sid) == []


# ---------------------------------------------------------------------------
# Helpers de formato
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "n, esperado",
    [(40000, "$40.000"), (1290, "$1.290"), (52450, "$52.450")],
)
def test_formato_precio(n, esperado):
    assert tools.formato_precio(n) == esperado


@pytest.mark.parametrize(
    "cantidad, unidad, esperado",
    [
        (0.25, "kg", "un cuarto kilo"),
        (0.5, "kg", "medio kilo"),
        (1, "kg", "1 kilo"),
        (1.5, "kg", "un kilo y medio"),
        (0.75, "kg", "0,75 kilos"),
        (2, "litro", "2 litros"),
        (1, "paquete", "1 paquete"),
        (1, "atado", "1 atado"),
    ],
)
def test_formato_cantidad(cantidad, unidad, esperado):
    assert tools.formato_cantidad(cantidad, unidad) == esperado


# ---------------------------------------------------------------------------
# ejecutar
# ---------------------------------------------------------------------------

def test_ejecutar_despacha_a_la_herramienta(sid):
    r = tools.ejecutar(sid, "agregar_al_carro", {"id": "papa", "cantidad": 1})
    assert r["codigo"] == "OK"
    assert tools.ejecutar(sid, "ver_carro", {})["datos"]["total"] == 1290


def test_ejecutar_ignora_args_desconocidos(sid):
    r = tools.ejecutar(sid, "agregar_al_carro", {"id": "papa", "cantidad": 1, "basura": "x"})
    assert r["codigo"] == "OK"


def test_ejecutar_ignora_args_desconocidos_en_ver_carro(sid):
    r = tools.ejecutar(sid, "ver_carro", {"foo": 1})
    assert r["codigo"] == "OK"
    assert r["ok"] is True


def test_ejecutar_herramienta_desconocida_devuelve_error(sid):
    r = tools.ejecutar(sid, "herramienta_inventada", {})
    assert r["ok"] is False
    assert r["codigo"] == "ERROR"
    assert isinstance(r["mensaje"], str) and r["mensaje"]


def test_ejecutar_captura_excepciones_por_args_faltantes(sid):
    # agregar_al_carro requiere 'id': la excepción no debe escapar
    r = tools.ejecutar(sid, "agregar_al_carro", {})
    assert r["ok"] is False
    assert r["codigo"] == "ERROR"
    assert isinstance(r["mensaje"], str)


# ---------------------------------------------------------------------------
# TOOLS_SCHEMA
# ---------------------------------------------------------------------------

def test_tools_schema_tiene_7_funciones():
    assert len(tools.TOOLS_SCHEMA) == 8


def test_tools_schema_formato_openai_y_nombres():
    nombres = set()
    for t in tools.TOOLS_SCHEMA:
        assert t["type"] == "function"
        f = t["function"]
        assert isinstance(f["name"], str) and f["name"]
        assert isinstance(f["description"], str) and f["description"]
        assert f["parameters"]["type"] == "object"
        assert "properties" in f["parameters"]
        nombres.add(f["name"])
    assert nombres == NOMBRES_TOOLS


def test_tools_schema_no_expone_session_id():
    for t in tools.TOOLS_SCHEMA:
        params = t["function"]["parameters"]
        assert "session_id" not in params["properties"]
        assert "session_id" not in params.get("required", [])


# ---------------------------------------------------------------------------
# ESPERANDO_POR_CODIGO
# ---------------------------------------------------------------------------

def test_esperando_falta_cantidad_es_cantidad():
    assert tools.ESPERANDO_POR_CODIGO["FALTA_CANTIDAD"] == "cantidad"


@pytest.mark.parametrize(
    "codigo, esperado",
    [
        ("CANTIDAD_INVALIDA", "cantidad"),
        ("PROPONER_CANTIDAD", "confirmacion"),
        ("CONFIRMAR_CONVERSION", "confirmacion"),
        ("CONFIRMAR_CANTIDAD", "confirmacion"),
        ("RESUMEN_REQUERIDO", "confirmacion"),
        ("PROPUESTA", "confirmacion"),
        ("OK", None),
        ("PRODUCTO_NO_EXISTE", None),
        ("NO_ESTA_EN_CARRO", None),
        ("CARRO_VACIO", None),
        ("CONFIRMADO", None),
        ("PENDIENTE_APROBACION", None),
    ],
)
def test_esperando_por_codigo(codigo, esperado):
    assert tools.ESPERANDO_POR_CODIGO[codigo] == esperado


def test_esperando_sin_stock_es_confirmacion_o_nulo():
    assert tools.ESPERANDO_POR_CODIGO["SIN_STOCK"] in {"confirmacion", None}


def test_esperando_cubre_todos_los_codigos_de_la_tabla():
    assert CODIGOS_TABLA <= set(tools.ESPERANDO_POR_CODIGO.keys())


# ---------------------------------------------------------------------------
# alerta_fraude y sincronización con el carro de la web
# ---------------------------------------------------------------------------

def test_alerta_fraude_emite_accion(sid):
    r = tools.alerta_fraude(sid, "me llamaron del banco")
    assert r["ok"] is True
    assert r["codigo"] == "ALERTA_FRAUDE"
    assert r["acciones"] == [{"tipo": "alerta_fraude"}]


def test_sincronizar_carro_reemplaza_y_resetea_resumen(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    tools.ver_carro(sid)
    cambio = tools.sincronizar_carro(sid, [{"id": "leche", "cantidad": 2}, {"id": "inexistente", "cantidad": 1}])
    assert cambio is True
    assert set(tools.get_sesion(sid).items) == {"leche"}
    r = tools.confirmar_pedido(sid, cliente_confirmo=True)
    assert r["codigo"] == "RESUMEN_REQUERIDO"


def test_sincronizar_carro_sin_cambios(sid):
    tools.agregar_al_carro(sid, "papa", 1)
    assert tools.sincronizar_carro(sid, [{"id": "papa", "cantidad": 1}]) is False


# ---------------------------------------------------------------------------
# El LLM no puede saltarse confirmaciones: confirmado/agregar solo valen con propuesta pendiente
# ---------------------------------------------------------------------------

def test_confirmado_sin_propuesta_se_ignora_fuera_de_rango(sid):
    r = tools.agregar_al_carro(sid, "papa", 20, unidad="kg", confirmado=True)
    assert r["codigo"] == "CONFIRMAR_CANTIDAD"


def test_confirmado_sin_propuesta_se_ignora_conversion(sid):
    r = tools.agregar_al_carro(sid, "palta", 3, unidad="unidad", confirmado=True)
    assert r["codigo"] == "CONFIRMAR_CONVERSION"


def test_confirmado_de_otro_producto_no_vale(sid):
    tools.agregar_al_carro(sid, "papa", 20)
    r = tools.agregar_al_carro(sid, "palta", 3, unidad="unidad", confirmado=True)
    assert r["codigo"] == "CONFIRMAR_CONVERSION"


def test_lo_de_siempre_agregar_sin_propuesta_devuelve_propuesta(sid):
    r = tools.lo_de_siempre(sid, agregar=True)
    assert r["codigo"] == "PROPUESTA"
    assert r["acciones"] == []


def test_receta_distinta_a_la_propuesta_no_se_agrega(sid):
    tools.agregar_receta(sid, "ensalada")
    r = tools.agregar_receta(sid, "cazuela", agregar=True)
    assert r["codigo"] == "PROPUESTA"


def test_unidad_es_obligatoria_en_schema():
    f = next(t["function"] for t in tools.TOOLS_SCHEMA if t["function"]["name"] == "agregar_al_carro")
    assert "unidad" in f["parameters"]["required"]
