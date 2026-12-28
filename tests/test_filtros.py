import numpy as np

from pathlib import Path

import pytest

from asistente_rag.buscador import NO_HAY_DATO, NO_HAY_PRODUCTO, buscar
from asistente_rag.documentos import Documento
from asistente_rag.filtros import cumple, extraer
from asistente_rag.fragmentos import Fragmento
from asistente_rag.indice import IndiceNumpy

# Usan el catálogo descargado (data/, que no está en git): en un clon limpio, como el del CI, se saltean.
con_catalogo = pytest.mark.skipif(
    not (Path(__file__).resolve().parent.parent / "data" / "documentos.jsonl").exists(),
    reason="falta el catálogo local (scripts/15_actualizar.py)",
)


def _documento(nombre="Campera Prueba", categoria="Camperas", **variante) -> Documento:
    variantes = [
        {"color": "BLANCO", "talle": "M", "precio": 50000.0, "oferta": False},
        {"color": "NEGRO", "talle": "XS", "precio": 30000.0, "oferta": False, **variante},
    ]
    return Documento(1, nombre, categoria, "u", "i", 1.0, 1.0, True, "", "De lino.", "", "", variantes)


def test_extrae_prenda_color_talle_y_precio():
    f = extraer("Busco una campera negra talle 44 por menos de 40 mil")
    assert f.prendas == ("campera",) and f.colores == ("negr",)
    assert f.talle == "44" and f.precio_max == 40000


def test_color_y_talle_tienen_que_ser_de_la_misma_variante():
    assert cumple(_documento(), extraer("campera blanca talle M"))
    assert not cumple(_documento(), extraer("campera blanca talle XS"))


def test_jean_oscuro_no_es_el_azul():
    azul = _documento("Jean Recto", "Pantalones", color="AZUL")
    azul.variantes.pop(0)
    assert not cumple(azul, extraer("quiero un jean oscuro"))


def test_fiesta_sin_prenda_sugiere_vestidos_y_monos():
    assert extraer("algo para una fiesta de 15").prendas == ("vestido", "mono")
    assert extraer("un top para las fiestas").prendas == ("top",)


def test_dice_que_no_segun_el_motivo():
    indice = IndiceNumpy([Fragmento(1, "descripcion", 0, "a")], np.array([[1.0]]), "m")
    vector = np.array([1.0])
    assert buscar("tenés bikinis?", vector, indice, [_documento()]).mensaje == NO_HAY_PRODUCTO
    assert buscar("hacen envíos?", vector, indice, [_documento()]).mensaje == NO_HAY_DATO


def test_campera_de_jean_exige_las_dos_cosas():
    f = extraer("camperas de jeans te quedan?")
    assert f.prendas == ("campera",) and f.material == "jean"
    jean = _documento("Jacket Azul")
    object.__setattr__(jean, "descripcion", "Campera de jean azul")
    combina = _documento()
    object.__setattr__(combina, "descripcion", "Combinala con un jean")
    assert cumple(jean, f) and not cumple(combina, f)


def test_remera_musculosa_incluye_la_que_solo_lo_dice_en_la_descripcion():
    f = extraer("quiero una remera musculosa")
    remera = _documento("Remera Prueba", "Remeras")
    assert not cumple(remera, f)
    object.__setattr__(remera, "descripcion", "La musculosa ideal")
    assert cumple(remera, f)


def test_trench_claro_y_mochila():
    assert extraer("un trench largo").prendas == ("trench",)
    negro = _documento()
    negro.variantes.pop(0)
    assert not cumple(negro, extraer("campera clara"))
    assert cumple(_documento("Aurora Bag", "Carteras"), extraer("mochila que tenes?"))


def test_destacados_y_ofertas_sin_prenda_responden_que_no_hay():
    indice = IndiceNumpy([Fragmento(1, "descripcion", 0, "a")], np.array([[1.0]]), "m")
    r = buscar("tenes alguna prenda destacada o en oferta?", np.array([1.0]), indice, [_documento()])
    assert r.mensaje == "No hay productos destacados ni en oferta por el momento"
    assert r.resultados == []


def test_pagos_envios_y_cambios_son_sin_dato_aunque_nombren_una_prenda_o_un_descuento():
    for pregunta in (
        "si te pago en transferencia tengo descuento?",
        "necesito cambiar el talle de la pollera que me compre",
        "a donde me llega el pedido?",
        "Envias productos al sur, soy de Rio Negro?",
    ):
        indice = IndiceNumpy([Fragmento(1, "descripcion", 0, "a")], np.array([[1.0]]), "m")
        assert buscar(pregunta, np.array([1.0]), indice, [_documento()]).mensaje == NO_HAY_DATO


def test_sueter_es_sweater():
    assert extraer("sueter para el verano").prendas == ("sweater",)


def test_producto_desconocido_y_conocido():
    from asistente_rag.vocabulario import producto_desconocido
    vocabulario = {"vestido", "campera", "roja"}
    assert producto_desconocido("¿Perfumes vendés?", vocabulario) == "perfumes"
    assert producto_desconocido("¿Tenés vestidos?", vocabulario) == ""
    assert producto_desconocido("¿Qué campera roja tenés?", vocabulario) == ""
    assert producto_desconocido("¿Tenés algo para la fiesta?", vocabulario) == ""


def test_navidad_con_prenda_no_es_un_tema_sin_dato():
    f = extraer("¿Camperas rojas tenés? Estoy buscando una para la Navidad.")
    assert f.prendas == ("campera",) and not f.sin_dato


def test_un_verbo_no_es_un_producto_desconocido():
    from asistente_rag.vocabulario import producto_desconocido
    assert producto_desconocido("¿Camisas formales para ir a trabajar tenés?", {"camisa", "camisas", "formales"}) == ""


@con_catalogo
def test_talle_inexistente_en_ese_color_dice_que_talles_hay():
    """"Camperas rojas en talle M": hay camperas rojas pero no en M; hay que decir en qué talles sí."""
    from asistente_rag.asistente import Asistente

    r = Asistente().responder("Camperas rojas en talle M")
    assert "No tenemos camperas en rojo en talle M" in r["frase"]
    assert "L y XL" in r["frase"]
    assert [p["nombre"] for p in r["productos"]] == ["Campera Esmeralda"]


@con_catalogo
def test_tarjeta_muestra_los_talles_del_color_pedido():
    from asistente_rag.asistente import Asistente

    r = Asistente().responder("Camperas rojas en talle M")
    assert "Talles disponibles: L, XL." in r["productos"][0]["detalles"]


@con_catalogo
def test_la_tarjeta_de_una_repregunta_sigue_el_color_de_la_charla():
    from asistente_rag.asistente import Asistente
    from asistente_rag.conversacion import Conversacion

    a, c = Asistente(), Conversacion()
    a.responder("¿Tenés alguna campera roja?", c)
    r = a.responder("¿Qué tela es?", c)
    assert "rojo" in r["productos"][0]["imagen"]
    assert "Talles disponibles: L, XL." in r["productos"][0]["detalles"]
