import numpy as np
import pytest

from asistente_rag.fragmentos import Fragmento
from asistente_rag.indice import IndiceNumpy


def _indice() -> IndiceNumpy:
    fragmentos = [
        Fragmento(1, "descripcion", 0, "a"),
        Fragmento(1, "medidas", 0, "b"),
        Fragmento(2, "descripcion", 0, "c"),
    ]
    vectores = np.array([[1.0, 0.0], [0.8, 0.6], [0.0, 1.0]])
    return IndiceNumpy(fragmentos, vectores, "modelo-prueba")


def test_ordena_por_similitud_y_no_repite_productos():
    resultados = _indice().buscar_productos(np.array([1.0, 0.0]), k=5)
    assert [r.fragmento.id_producto for r in resultados] == [1, 2]
    assert resultados[0].fragmento.texto == "a"  # el mejor fragmento del producto 1


def test_guardar_y_cargar(tmp_path):
    _indice().guardar(tmp_path)
    cargado = IndiceNumpy.cargar(tmp_path)
    assert cargado.modelo == "modelo-prueba"
    assert cargado.buscar_productos(np.array([0.0, 1.0]), k=1)[0].fragmento.id_producto == 2


def test_exige_un_vector_por_fragmento():
    with pytest.raises(ValueError):
        IndiceNumpy([], np.zeros((1, 2)), "x")
