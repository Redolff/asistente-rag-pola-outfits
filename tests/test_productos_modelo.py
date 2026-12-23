from asistente_rag.productos_modelo import ContestadorModelo
from tests.test_productos import doc


class Falso:
    def __init__(self, texto):
        self.texto = texto

    def redactar(self, mensajes):
        return self.texto


def contestar(texto):
    d = doc("Vestido X", descripcion="Largo 94 cm, confeccionado en algodón.")
    return ContestadorModelo(redactor=Falso(texto))("¿cuánto mide?", [d])[0]


def test_el_modelo_dice_que_no_hay_dato():
    r = contestar("NO_HAY_DATO")
    assert not r.tiene_dato and "No tengo ese dato" in r.texto


def test_se_descarta_un_numero_que_no_esta_en_la_ficha():
    r = contestar("Mide 99 cm de largo.")
    assert not r.tiene_dato


def test_se_acepta_un_numero_de_la_ficha():
    r = contestar("Mide 94 cm de largo.")
    assert r.tiene_dato and "94" in r.texto
