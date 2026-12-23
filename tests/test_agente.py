"""Barandas del agente: se prueban sin modelo ni datos reales (la respuesta final la inventamos nosotros)."""

from types import SimpleNamespace

from asistente_rag.agente import Agente, Corrida
from asistente_rag.documentos import Documento


def _doc(nombre: str) -> Documento:
    return Documento(1, nombre, "Camperas", "u", "i", 1.0, 1.0, True, "", "Ficha.", "", "", [])


def _agente() -> Agente:
    g = Agente.__new__(Agente)
    g.a = SimpleNamespace(documentos=[_doc("Campera Esmeralda"), _doc("Jean Straight Crop Blue")])
    return g


def _corrida(vistos=(), textos=("$142.000",), pasos=1) -> Corrida:
    c = Corrida()
    c.vistos, c.textos, c.pasos = set(vistos), list(textos), [{}] * pasos
    return c


def test_acepta_una_respuesta_con_lo_que_devolvio_la_herramienta():
    ok = _agente()._verificar("¿camperas?", "Tenemos la Campera Esmeralda a $142.000.", _corrida({"Campera Esmeralda"}))
    assert ok == ""


def test_rechaza_un_producto_que_ninguna_herramienta_devolvio():
    motivo = _agente()._verificar("¿camperas?", "Te recomiendo el Jean Straight Crop Blue.", _corrida({"Campera Esmeralda"}))
    assert "ninguna herramienta" in motivo


def test_rechaza_un_precio_inventado():
    motivo = _agente()._verificar("¿camperas?", "La Campera Esmeralda cuesta $99.000.", _corrida({"Campera Esmeralda"}))
    assert "números" in motivo


def test_rechaza_hablar_de_productos_sin_usar_herramientas():
    motivo = _agente()._verificar("¿camperas?", "Tenemos la Campera Esmeralda.", _corrida({"Campera Esmeralda"}, pasos=0))
    assert motivo


def test_rechaza_el_nombre_de_una_herramienta_como_respuesta():
    assert _agente()._verificar("¿envíos?", "Datos_tienda. tema.envíos", _corrida())


def test_acepta_un_saludo_sin_herramientas():
    assert _agente()._verificar("hola", "¡Hola! ¿En qué te puedo ayudar hoy?", _corrida(pasos=0)) == ""


def test_llamada_escrita_como_texto_se_convierte_en_llamada():
    ll = Agente._llamada_en_texto('Datos_tienda\n{"tema":"envíos"}')
    assert ll == [{"function": {"name": "datos_tienda", "arguments": {"tema": "envíos"}}}]
    assert Agente._llamada_en_texto("Hola, ¿en qué te ayudo?") == []
