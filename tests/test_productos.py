from asistente_rag.documentos import Documento
from asistente_rag.productos import contestar, nombrados, nombre_inexistente, tablas


def doc(nombre, descripcion="", medidas=""):
    return Documento(id=1, nombre=nombre, categoria="", url="", imagen="", precio_min=0, precio_max=0,
                     disponible=True, texto="", descripcion=descripcion, medidas=medidas,
                     disponibilidad="", variantes=[])


def test_tabla_con_talles_en_las_columnas():
    d = doc("Vestido X", medidas="Talle | S | M\nContorno busto (cm) | 94 | 98")
    assert contestar("¿cuánto mide de busto en talle M?", [d])[0].texto.endswith("98.")


def test_tabla_de_costado_y_lineas_sueltas():
    d = doc("Musculosa X", medidas="Medidas | CONTORNO | LARGO\nS | 39 cm | 50 cm\nL | 44 cm | 53 cm")
    assert contestar("¿qué largo tiene en talle L?", [d])[0].texto.endswith("53 cm.")
    t = doc("Tote X", descripcion="Medidas:\nLargo: 45cm\nAncho: 13cm")
    assert [m.valor for m in tablas(t)] == ["45cm", "13cm"]


def test_lineas_talle_en_la_descripcion():
    d = doc("Campera X", descripcion="-Talle S: Ancho 52 cm, largo 55 cm.\n-Talle M: Ancho 54 cm, largo 56 cm.")
    assert contestar("¿cuánto mide de ancho en talle M?", [d])[0].texto.endswith("54 cm.")


def test_copia_la_frase_y_no_inventa():
    d = doc("Camisa Brillo", descripcion="Confeccionada en poplin, elegante.\nLavar a mano.")
    assert "poplin" in contestar("¿de qué tela es?", [d])[0].texto
    r = contestar("¿se transparenta?", [d])[0]
    assert not r.tiene_dato and "No tengo ese dato" in r.texto


def test_talle_que_no_esta_en_la_tabla():
    d = doc("Vestido X", medidas="Talle | S | M\nContorno busto (cm) | 94 | 98")
    r = contestar("¿cuánto mide de busto en talle XXL?", [d])[0]
    assert not r.tiene_dato and "S, M" in r.texto


def test_el_nombre_exige_la_prenda_correcta():
    docs = [doc("Aurora Bag"), doc("Campera Esmeralda"), doc("Chaleco Sastrero Qmqp321"), doc("Pantalón Sastrero Qmqp340")]
    assert [d.nombre for d in nombrados("¿qué tela es la Campera Esmeralda?", docs)] == ["Campera Esmeralda"]
    assert [d.nombre for d in nombrados("largo del chaleco sastrero en 3", docs)] == ["Chaleco Sastrero Qmqp321"]
    assert nombrados("¿cuánto mide la Campera Aurora?", docs) == []
    assert nombre_inexistente("¿cuánto mide la Campera Aurora?", docs)
    assert not nombre_inexistente("¿cuánto mide la Campera Esmeralda?", docs)


def test_talle_unico_con_tabla_de_una_columna():
    d = doc("Sweater X", medidas="En cm | TALLE ÚNICO\nBusto | 58\nLargo | 53")
    assert contestar("¿cuánto mide de largo en talle M?", [d])[0].texto.endswith("(talle único): 53.")
    assert "Busto: 58" in contestar("¿me entra?", [d])[0].texto


def test_que_medidas_tiene_muestra_todas():
    d = doc("Tote X", descripcion="Medidas:\nLargo: 45cm\nAncho: 13cm\nAlto: 27cm")
    r = contestar("¿qué medidas tiene la Tote X?", [d])[0]
    assert r.tiene_dato and all(x in r.texto for x in ("45", "13", "27"))


def test_nombre_inexistente_con_prendas_de_patron_con_grupos():
    # "sweater" tiene grupos en su patrón: antes rompía con un error en vez de contestar
    docs = [doc("Sweater Nadia")]
    assert not nombre_inexistente("¿De qué es el Sweater Nadia?", docs)
    assert nombre_inexistente("¿De qué es el Sweater Luna?", docs)
