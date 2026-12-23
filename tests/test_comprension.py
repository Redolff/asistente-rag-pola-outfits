from asistente_rag.comprension import a_filtros


def test_convierte_la_salida_del_modelo_en_filtros():
    f = a_filtros({"prendas": ["campera"], "colores": ["negro"], "talle": "M", "precio_max": 50000,
                   "material": "jean", "oferta": True})
    assert f.prendas == ("campera",) and f.colores == ("negr",) and f.material == "jean"
    assert f.talle == "m" and f.precio_max == 50000 and f.oferta


def test_descarta_lo_que_el_codigo_no_conoce():
    f = a_filtros({"prendas": ["nave"], "colores": ["fucsia"], "material": "oro",
                   "precio_max": "barato", "oferta": "si"})
    assert f.prendas == () and f.colores == () and f.material == ""
    assert f.precio_max == 0 and not f.oferta
