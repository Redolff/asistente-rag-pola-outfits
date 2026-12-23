from asistente_rag.documentos import (
    formatear_precio,
    limpiar_html,
    normalizar_mayusculas,
    producto_a_documento,
)


def test_limpiar_html_saca_etiquetas_y_entidades():
    crudo = '<p style="x">ELECCI&Oacute;N <strong>ideal</strong></p><ul><li>uno</li><li>dos</li></ul>'
    assert limpiar_html(crudo) == "ELECCIÓN ideal\n- uno\n- dos"


def test_limpiar_html_tabla_una_fila_por_linea():
    crudo = "<table><tr>\n<td>TALLE</td>\n<td>S</td>\n<td>M</td>\n</tr><tr>\n<td>BUSTO</td>\n<td>94</td>\n<td>98</td></tr></table>"
    assert limpiar_html(crudo) == "TALLE | S | M\nBUSTO | 94 | 98"


def test_mayusculas_se_normalizan_pero_el_texto_normal_no():
    assert normalizar_mayusculas("ES UNA PRENDA. IDEAL PARA VOS") == "Es una prenda. Ideal para vos"
    assert normalizar_mayusculas("Ya viene bien escrito") == "Ya viene bien escrito"
    assert normalizar_mayusculas("-TAMAÑO IDEAL: COMPACTO") == "-Tamaño ideal: compacto"


def test_tabla_conserva_talles_en_mayuscula():
    assert normalizar_mayusculas("TALLE | S | XL") == "Talle | S | XL"


def test_formatear_precio_argentino():
    assert formatear_precio(94900) == "$94.900"
    assert formatear_precio(1250000) == "$1.250.000"


def _producto(**cambios):
    base = {
        "id": 1,
        "name": "VESTIDO PRUEBA",
        "handle": "vestido-prueba",
        "description": "<p>UN VESTIDO LINDO</p>",
        "categories": [{"name": "VESTIDOS"}],
        "images": [{"src": "https://img/1.jpg"}],
        "attributes": ["Color", "Talle"],
        "variants": [
            {"price": "1000.00", "promotional_price": None, "stock": 2, "stock_management": True,
             "visible": True, "values": ["AZUL", "S"]},
            {"price": "1200.00", "promotional_price": None, "stock": 0, "stock_management": True,
             "visible": True, "values": ["AZUL", "M"]},  # sin stock: no debe aparecer
            {"price": "1200.00", "promotional_price": "900.00", "stock": 1, "stock_management": True,
             "visible": True, "values": ["ROJO", "XL"]},
        ],
    }
    return {**base, **cambios}


def test_documento_incluye_lo_importante_y_la_fuente():
    d = producto_a_documento(_producto())
    assert d.texto.startswith("Vestido Prueba. Categoría: Vestidos.")
    assert "Colores disponibles: Azul, Rojo." in d.texto
    assert "Talles disponibles: S, XL." in d.texto  # el M no tiene stock
    assert "Precio: $900 a $1.000." in d.texto  # usa el precio promocional
    assert d.url == "https://polaoutfits.com.ar/productos/vestido-prueba/"
    assert d.imagen == "https://img/1.jpg" and d.disponible


def test_producto_sin_stock_se_marca_y_no_inventa_talles():
    sin_stock = [{"price": "1000.00", "stock": 0, "stock_management": True, "visible": True, "values": ["AZUL", "S"]}]
    d = producto_a_documento(_producto(variants=sin_stock))
    assert not d.disponible
    assert "Sin stock" in d.texto and "Talles disponibles" not in d.texto


def test_tabla_con_primera_celda_vacia_no_toca_los_talles():
    assert normalizar_mayusculas("| S | M | L") == "| S | M | L"
