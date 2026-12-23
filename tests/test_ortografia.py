from asistente_rag.ortografia import corregir

VALIDAS = {"campera", "talle", "vestidos", "medias", "arena"}
CONOCIDAS = {"medida", "tela"}  # raíces de palabras que aparecen en las fichas


def test_corrige_tipeos_de_prendas():
    assert corregir("cmpera roja", VALIDAS, CONOCIDAS) == "campera roja"
    assert corregir("pantalon tallle L", VALIDAS, CONOCIDAS) == "pantalon talle L"
    assert corregir("tenes vestidoss?", VALIDAS, CONOCIDAS) == "tenes vestidos?"


def test_no_toca_palabras_del_catalogo_ni_parecidos_dudosos():
    assert corregir("¿Qué medidas tiene?", VALIDAS, CONOCIDAS) == "¿Qué medidas tiene?"
    assert corregir("a qué hora abren", VALIDAS, CONOCIDAS) == "a qué hora abren"  # "arena" no
