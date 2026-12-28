from asistente_rag.novedades import cambios, raros


def doc(id, nombre, precio=50000.0, talles=("M",), disponible=True, descripcion="Una prenda."):
    return {"id": id, "nombre": nombre, "precio_min": precio, "precio_max": precio, "disponible": disponible,
            "descripcion": descripcion, "variantes": [{"color": "Negro", "talle": t} for t in talles]}


def test_sin_cambios():
    assert cambios([doc(1, "A")], [doc(1, "A")]) == []


def test_altas_bajas_precio_y_talles():
    antes = [doc(1, "A"), doc(2, "B"), doc(3, "C", talles=("M", "L"))]
    despues = [doc(1, "A", precio=60000.0), doc(3, "C", talles=("M",)), doc(4, "D")]
    assert cambios(antes, despues) == [
        "Nuevo: D ($50.000)",
        "Ya no está: B",
        "Precio: A: $50.000 -> $60.000",
        "Variantes: C: se agotó: Negro L",
    ]


def test_avisa_precio_mal_cargado_y_ficha_vacia():
    lineas = raros([doc(1, "A"), doc(2, "B"), doc(3, "C", precio=54.8), doc(4, "D", descripcion=" ")])
    assert lineas == ["Precio raro: C: $55", "Sin descripción: D"]
