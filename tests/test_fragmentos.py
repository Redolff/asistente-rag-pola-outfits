from asistente_rag.documentos import Documento
from asistente_rag.fragmentos import fragmentar


def contar_palabras(texto: str) -> int:
    """Contador simple para no cargar el modelo en los tests."""
    return len(texto.split())


def _documento(**cambios) -> Documento:
    base = dict(
        id=7, nombre="Vestido Prueba", categoria="Vestidos", url="u", imagen="i",
        precio_min=1.0, precio_max=1.0, disponible=True, texto="",
        descripcion="Tela suave. Calce cómodo.", medidas="", disponibilidad="Talles disponibles: S, M.",
    )
    return Documento(**{**base, **cambios})


def test_un_fragmento_por_seccion_y_todos_con_contexto():
    fragmentos = fragmentar(_documento(medidas="Talle | S\nBusto | 94"), contar_palabras, 50)
    assert [f.seccion for f in fragmentos] == ["descripcion", "medidas", "disponibilidad"]
    assert all(f.texto.startswith("Vestido Prueba. Categoría: Vestidos.") for f in fragmentos)
    assert all(f.id_producto == 7 for f in fragmentos)


def test_seccion_larga_se_parte_sin_pasarse_ni_perder_texto():
    descripcion = "Uno dos tres cuatro. Cinco seis siete ocho.\nNueve diez once doce."
    partes = [
        f for f in fragmentar(_documento(descripcion=descripcion), contar_palabras, 9)
        if f.seccion == "descripcion"
    ]
    assert len(partes) == 3
    assert all(contar_palabras(f.texto) <= 9 for f in partes)
    cuerpo = " ".join(f.texto.split("\n", 1)[1] for f in partes)
    assert cuerpo.split() == descripcion.split()


def test_tabla_partida_repite_la_fila_de_talles():
    medidas = "Talle | S | M\nBusto | 94 | 98\nCintura | 92 | 96"
    partes = [
        f for f in fragmentar(_documento(medidas=medidas), contar_palabras, 15)
        if f.seccion == "medidas"
    ]
    assert len(partes) == 2
    assert all("Talle | S | M" in f.texto for f in partes)


def test_seccion_vacia_no_genera_fragmento():
    assert "medidas" not in {f.seccion for f in fragmentar(_documento(), contar_palabras, 50)}


def test_se_repite_el_encabezado_aunque_no_diga_talle():
    medidas = "En cm | S | M\nBusto | 94 | 98\nCintura | 92 | 96"
    partes = [
        f for f in fragmentar(_documento(medidas=medidas), contar_palabras, 16)
        if f.seccion == "medidas"
    ]
    assert len(partes) == 2
    assert all("En cm | S | M" in f.texto for f in partes)
