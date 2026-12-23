from asistente_rag.evaluacion import calificar, precision, resumir


def _caso(esperados, tipo="atributo"):
    return {"pregunta": "p", "tipo": tipo, "esperados": esperados}


def test_basta_un_producto_correcto():
    assert calificar(_caso(["A", "B"]), ["X", "B"]).bien
    assert not calificar(_caso(["A"]), ["X", "Y"]).bien


def test_sin_productos_esperados_solo_vale_no_devolver_nada():
    assert calificar(_caso([], "sin_producto"), []).bien
    assert not calificar(_caso([], "sin_producto"), ["X"]).bien


def test_resumen_por_tipo():
    notas = [calificar(_caso(["A"]), ["A"]), calificar(_caso(["A"]), ["B"])]
    assert resumir(notas) == {"atributo": (1, 2)}


def test_precision_cuenta_lo_que_se_cuela():
    casos = [_caso(["A"]), _caso([], "sin_producto")]
    notas = [calificar(casos[0], ["A", "X"]), calificar(casos[1], [])]
    assert precision(notas, casos) == (1, 2)
