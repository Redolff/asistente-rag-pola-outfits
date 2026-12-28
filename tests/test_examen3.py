"""Los casos que fallaron en el examen 3 (28/12), sin depender del catálogo real."""

import numpy as np

from asistente_rag.asistente import Asistente
from asistente_rag.buscador import buscar
from asistente_rag.documentos import Documento
from asistente_rag.filtros import cumple, extraer
from asistente_rag.fragmentos import Fragmento
from asistente_rag.indice import IndiceNumpy


def doc(id, nombre, categoria, descripcion="", disponible=True):
    variantes = [{"color": "NEGRO", "talle": "M", "precio": 50000.0, "oferta": False}]
    return Documento(id, nombre, categoria, "u", "i", 50000.0, 50000.0, disponible, "", descripcion, "", "", variantes)


def test_ropa_no_incluye_carteras():
    f = extraer("y la ropa mas cara?")
    assert not cumple(doc(1, "Eloise Bag", "Carteras"), f)
    assert cumple(doc(2, "Trench Largo", "Camperas"), f)


def test_accesorios_son_las_carteras_aunque_diga_fiesta():
    assert extraer("tenes accesorios para fiesta?").prendas == ("cartera",)


def test_al_cuerpo():
    f = extraer("remeras ajustadas?")
    assert cumple(doc(1, "Musculosa Brisa", "Remeras", "Musculosa de morley y al cuerpo."), f)
    assert extraer("algo que no sea ajustado").material == ""
    assert not cumple(doc(2, "Remera Lisa", "Remeras", "Calce regular: ni muy ajustado ni muy suelto."), f)


def test_dos_prendas_muestran_de_las_dos():
    docs = [doc(i, f"Campera {i}", "Camperas") for i in range(1, 6)] + [doc(6, "Sweater Uno", "Sweaters")]
    fragmentos = [Fragmento(d.id, "descripcion", 0, d.nombre) for d in docs]
    vectores = np.array([[1.0, 0.0]] * 5 + [[0.0, 1.0]], dtype=np.float32)  # el sweater queda último
    indice = IndiceNumpy(fragmentos, vectores, "prueba")
    r = buscar("buzos o camperas", np.array([1.0, 0.0], dtype=np.float32), indice, docs)
    assert 6 in [x.fragmento.id_producto for x in r.resultados] and len(r.resultados) == 4


def test_tipos_de_ropa_enumera_solo_lo_que_hay():
    a = Asistente.__new__(Asistente)
    a.documentos = [doc(1, "Pantalón A", "Pantalones"), doc(2, "Vestido B", "Vestidos"), doc(3, "Mono C", "Vestidos", disponible=False)]
    assert a._tipos_de_ropa("¿Que tipo de ropa tenes?") == "Tenemos pantalones y vestidos. ¿Qué estás buscando?"
    assert a._tipos_de_ropa("que ropa tenes para una boda?") == ""
