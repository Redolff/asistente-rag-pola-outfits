import json

from asistente_rag.respuesta_modelo import RespondedorModelo
from tests.test_productos import doc


def verificar(salida, candidatos, todos=()):
    return RespondedorModelo(todos=list(todos)).verificar(json.dumps(salida), candidatos, "pregunta")


A, B, C = doc("Vestido Uno", "Vestido de lino."), doc("Remera Dos", "Remera de algodón."), doc("Mono Tres", "Mono liso.")


def test_acepta_productos_de_la_lista_y_ignora_el_parentesis():
    r = verificar({"texto": "Te recomiendo el Vestido Uno, de lino.", "productos": ["Vestido Uno (Vestidos)"]}, [A, B])
    assert not r.motivo_rechazo and r.productos == [A]


def test_rechaza_un_producto_que_no_esta_en_la_lista():
    assert "fuera de la lista" in verificar({"texto": "Mirá el Mono Tres.", "productos": ["Mono Tres"]}, [A, B], [A, B, C]).motivo_rechazo


def test_rechaza_nombrar_en_el_texto_algo_de_la_tienda_que_no_se_dio():
    r = verificar({"texto": "También el Mono Tres te queda bien.", "productos": ["Vestido Uno"]}, [A, B], [A, B, C])
    assert "no estaba en la lista" in r.motivo_rechazo


def test_rechaza_numeros_inventados_envios_e_ingles():
    assert verificar({"texto": "Cuesta 999 pesos.", "productos": ["Vestido Uno"]}, [A]).motivo_rechazo
    assert verificar({"texto": "Tiene envío gratis.", "productos": ["Vestido Uno"]}, [A]).motivo_rechazo
    assert verificar({"texto": "Both son ideales.", "productos": ["Vestido Uno"]}, [A]).motivo_rechazo


def test_rechaza_lo_que_no_es_json():
    assert RespondedorModelo().verificar("hola", [A]).motivo_rechazo


def test_rechaza_una_caracteristica_que_no_esta_en_la_ficha():
    r = verificar({"texto": "El Vestido Uno es elástico y de lino.", "productos": ["Vestido Uno"]}, [A])
    assert "elast" in r.motivo_rechazo
    assert not verificar({"texto": "El Vestido Uno es de lino.", "productos": ["Vestido Uno"]}, [A]).motivo_rechazo


def test_voseo_cambia_el_tuteo_del_modelo():
    from asistente_rag.respuesta_modelo import voseo

    assert voseo("También puedes considerar la Pollera Berry") == "También podés considerá la Pollera Berry".replace("considerá", "considerar")
    assert voseo("Puedes verlo") == "Podés verlo"
    assert voseo("Te recomiendo el Mono") == "Te recomiendo el Mono"
