from asistente_rag.conversacion import Conversacion
from asistente_rag.filtros import extraer
from asistente_rag.tienda import responder

DATOS = {
    "envios_todo_el_pais": True, "cuotas_sin_interes": 3, "descuento_transferencia": 15,
    "medios_de_pago": ["A", "B", "C"], "direccion_local": "Calle 1", "dias_para_cambios": 15,
    "email": "x@y.com",
}


def texto(pregunta):
    r = responder(pregunta, DATOS)
    return " ".join(r.lineas) if r else None


def test_cada_tema_responde_con_el_dato_de_la_web():
    assert "todo el país" in texto("Envias al sur?")
    assert "3 cuotas sin interés" in texto("tengo cuotas con tarjeta?")
    assert "15% de descuento" in texto("hay descuento si transfiero? transferencia")
    assert "Calle 1" in texto("donde queda el local?")
    assert "15 días" in texto("necesito cambiar el talle de la pollera")


def test_lo_que_la_web_no_dice_se_avisa():
    r = responder("a que hora abren?", DATOS)
    assert r.sin_dato and r.contacto
    assert responder("cuanto tarda en llegar?", DATOS).sin_dato


def test_una_pregunta_de_productos_no_es_de_la_tienda():
    assert responder("campera roja tenes?", DATOS) is None
    assert responder("campera roja", {}) is None


def test_repregunta_hereda_prenda_y_reemplaza_color():
    charla = Conversacion()
    charla.recordar(extraer("campera roja"), [])
    filtros, hereda = charla.completar("y blanca?", extraer("y blanca?"))
    assert hereda and filtros.prendas == ("campera",) and filtros.colores == ("blanc",)
    filtros, hereda = charla.completar("en talle M?", extraer("en talle M?"))
    assert hereda and filtros.colores == ("roj",) and filtros.talle.lower() == "m"


def test_una_prenda_nueva_corta_la_herencia():
    charla = Conversacion()
    charla.recordar(extraer("campera roja"), [])
    filtros, hereda = charla.completar("y pantalones negros?", extraer("y pantalones negros?"))
    assert not hereda and filtros.prendas == ("pantalon",)


def test_pregunta_si_es_bot_o_persona():
    from asistente_rag.asistente import Asistente
    for q in ["¿Es un bot o la dueña?", "sos una persona?", "estoy hablando con un robot?", "sos real?"]:
        assert Asistente._identidad(q), q
    for q in ["¿tenés camisas?", "una camisa de persona grande", "quiero hablar con la dueña"]:
        assert not Asistente._identidad(q), q


def test_pedido_de_parecidos_se_reconoce():
    import re
    from asistente_rag.asistente import Asistente
    from asistente_rag.filtros import normalizar
    for q in ["tenes alguna similar?", "algo parecido a la camisa brillo", "algo como el vestido quequen"]:
        assert re.search(Asistente.SIMILAR, normalizar(q)), q
    assert not re.search(Asistente.SIMILAR, normalizar("¿qué tela es la camisa brillo?"))


def test_whatsapp_bot_o_duena_no_es_pregunta_por_el_asistente():
    from asistente_rag.asistente import Asistente
    r = Asistente._identidad("¿El WhatsApp que me pasás es un bot o es la dueña?")
    assert "WhatsApp" in r and "dueña" in r and not r.startswith("Soy un asistente")
