from asistente_rag.contacto import cargar, extraer_whatsapp, guardar


def test_saca_solo_el_numero_del_enlace():
    html = '<a href="https://wa.me/541100000000?text=Hola">Escribinos</a>'
    assert extraer_whatsapp(html) == "https://wa.me/541100000000"
    assert extraer_whatsapp("<p>sin enlace</p>") == ""


def test_guardar_y_cargar(tmp_path):
    assert cargar(tmp_path) == ""
    guardar("https://wa.me/541100000000", tmp_path)
    assert cargar(tmp_path) == "https://wa.me/541100000000"
