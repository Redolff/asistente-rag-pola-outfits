import httpx

from asistente_rag.asistente import ficha_para_mostrar
from asistente_rag.documentos import Documento
from asistente_rag.filtros import extraer
from asistente_rag.frases import frase
from asistente_rag.generacion import FRASE_FIJA, armar_mensajes, presentacion

DOC = Documento(
    1, "Vestido Prueba", "Vestidos", "https://x/vestido/", "i", 94900.0, 94900.0, True,
    "", "Tela suave.", "", "Talles disponibles: S.\nPrecio: $94.900.", [],
)


class Falso:
    def __init__(self, texto="", error=False):
        self.texto, self.error = texto, error

    def redactar(self, mensajes):
        if self.error:
            raise httpx.ConnectError("apagado")
        return self.texto


def test_al_modelo_no_se_le_pasan_precios():
    _, usuario = armar_mensajes("tenés vestidos?", [DOC])
    assert "Vestido Prueba" in usuario["content"] and "94.900" not in usuario["content"]


def test_acepta_una_frase_limpia():
    assert presentacion(Falso("¡Mirá estas opciones!"), "p", [DOC]) == "¡Mirá estas opciones!"


def test_descarta_lo_que_le_corresponde_al_codigo_o_si_no_hay_modelo():
    for redactor in (Falso("Están en oferta"), Falso("Sale $500"), Falso(""), Falso(error=True), None):
        assert presentacion(redactor, "p", [DOC]) == FRASE_FIJA


def test_los_datos_salen_del_catalogo():
    ficha = ficha_para_mostrar(DOC)
    assert ficha["detalles"] == ["Talles disponibles: S.", "Precio: $94.900."]
    assert ficha["url"] == "https://x/vestido/"


def test_la_foto_sigue_al_color_pedido():
    variantes = [
        {"color": "BLANCO", "imagen": "blanca.png"},
        {"color": "ROJO", "imagen": "roja.png"},
    ]
    d = Documento(2, "Top", "Camisas", "u", "principal.png", 1.0, 1.0, True, "", "", "", "", variantes)
    assert ficha_para_mostrar(d, ("roj",))["imagen"] == "roja.png"
    assert ficha_para_mostrar(d)["imagen"] == "principal.png"


def test_la_frase_dice_lo_que_se_pidio():
    f = extraer("quiero una campera de jean")
    assert frase(f, 3, 3) == "Encontré 3 camperas de jean:"
    assert frase(extraer("remeras en blanco"), 4, 9) == "Te muestro 4 de 9 remeras en blanco:"
    assert frase(extraer("algo lindo"), 4, 70) == "Esto es lo más parecido que encontré:"
