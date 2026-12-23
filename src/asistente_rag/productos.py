"""Preguntas sobre UN producto ("¿qué tela es?", "¿cuánto mide de busto en M?").

Primera versión, por reglas: el código copia la frase de la descripción o el número de la tabla
de medidas, así que no puede inventar. Si la ficha no lo dice, contesta que no tiene el dato.
Después se compara con un modelo de lenguaje.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from asistente_rag.documentos import Documento
from asistente_rag.filtros import PRENDAS, normalizar

# --- Qué tipo de pregunta es -------------------------------------------------------------
MEDIDA = r"\b(mide|miden|medidas?|medir|largo|ancho|alto|busto|pecho|cintura|cadera|contorno|hombros?|ruedo|manga|tiro)\b"
AJUSTE = r"\b(me (entra|queda|va|calza)|entra|calce|calza|que talle|talle me|como se (que )?talle|talla)\b"
COMPOSICION = r"\b(tela|telas|material|composicion|compuesto|hecho|hecha|confeccion\w*|tejido)\b"
DISPONIBLE_COLOR = r"\b(colores|que color|en que color|de que color(es)?|color(es)? (hay|tiene|viene|vienen|disponibles))\b"
DISPONIBLE_TALLE = r"\b(talles (hay|tiene|tienen|quedan|disponibles|vienen|viene)|que talles|en que talles|talles disponibles|hay talle)\b"
PREGUNTA_DE_PRODUCTO = f"{MEDIDA}|{AJUSTE}|{COMPOSICION}|{DISPONIBLE_COLOR}|{DISPONIBLE_TALLE}|\\b(de que es|que lleva|de que esta)\\b"
BUSCANDO = r"^(tenes|tienen|hay|quiero|busco|mostrame|mostra|queda|quedan|me mostras)\b"

NOMBRES_GENERICOS = {
    "campera", "pantalon", "vestido", "mono", "camisa", "blusa", "remera", "top", "sweater", "chaleco",
    "jacket", "cartera", "tote", "bag", "bolso", "mochila", "short", "pollera", "musculosa", "chomba",
    "baguette", "botas", "trench", "buzo", "malla",
}
RELLENO_NOMBRE = {"de", "en", "la", "el", "las", "los", "oportunidad", "ultimas", "stock"}
# palabras que también aparecen en las preguntas ("¿qué largo tiene?"): no sirven para reconocer un nombre
PALABRA_COMUN = {"largo", "corto", "ancho", "alto"}
PALABRAS_SUELTAS = {
    "tipo", "puede", "tiene", "tienen", "viene", "trae", "hay", "es", "son", "se", "la", "el", "los", "las",
    "un", "una", "de", "del", "que", "con", "sin", "por", "para", "como", "cual", "cuales", "si", "no",
    "mas", "muy", "lleva", "tenes", "esta", "esto", "eso", "ese", "esa", "este", "estos", "cuanto", "mi",
    "algo", "alguna", "tela", "telas", "material", "composicion", "talle", "talla", "forma", "decime",
    "dice", "dicen", "sabes", "saber", "puedo", "quiero", "queria", "y", "o", "a", "en", "al", "lo",
}
TALLE = (r"\btalle\s+(xxxl|xxl|xl|xs|s|m|l|\d{1,2})\b"
         r"|\ben\s+(?:el\s+|un\s+)?(xxxl|xxl|xl|xs|s|m|l|\d{2})\b")

MATERIAL_CONOCIDO = (r"\b(lino|algodon|ecocuero|cuero|jean|denim|poliester|nylon|neoprene|rayon|viscosa|lana|seda|"
                     r"lycra|bengalina|gabardina|poplin|tencel|satin|modal|lurex)\b")
DIMENSIONES = {  # palabra de la pregunta -> cómo se llama en las tablas
    "busto": r"busto|pecho", "pecho": r"busto|pecho", "cintura": r"cintura", "cadera": r"cadera",
    "hombro": r"hombro", "hombros": r"hombro", "ruedo": r"ruedo", "manga": r"manga", "tiro": r"tiro",
    "largo": r"largo", "ancho": r"ancho", "alto": r"alto", "contorno": r"contorno",
}


@dataclass(frozen=True)
class Medida:
    nombre: str
    por_talle: dict[str, str] = field(default_factory=dict)  # vacío: una sola medida
    valor: str = ""


def _unidad(texto: str) -> str:
    return texto.strip()


def _tokens(texto: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", normalizar(texto))


def _singular(token: str) -> str:
    return token[:-1] if len(token) > 3 and token.endswith("s") else token


# --- Encontrar de qué producto se habla --------------------------------------------------
def _distintivos(d: Documento) -> set[str]:
    tokens = {_singular(t) for t in _tokens(d.nombre)}
    return {t for t in tokens if t not in NOMBRES_GENERICOS | RELLENO_NOMBRE | PALABRA_COMUN and not re.search(r"\d", t)}


def _es_prenda(palabra: str, nombre: str) -> bool:
    """¿'campera' describe a un producto que se llama 'Jacket Brody Blue'?"""
    return any(re.fullmatch(patron, palabra) and re.search(rf"\b({patron})\b", normalizar(nombre))
               for patron, _ in PRENDAS.values())


def _prenda_contradice(pregunta: str, d: Documento, propios: set[str]) -> bool:
    """'Campera Aurora' no es 'Aurora Bag': la prenda dicha justo antes del nombre tiene que ser la suya."""
    tokens = _tokens(pregunta)
    for i, t in enumerate(tokens):
        if i and _singular(t) in propios:
            antes = tokens[i - 1]
            if any(re.fullmatch(p, antes) for p, _ in PRENDAS.values()) and not _es_prenda(antes, d.nombre):
                return True
    return False


def nombrados(pregunta: str, documentos: list[Documento]) -> list[Documento]:
    """Productos cuyo nombre aparece en la pregunta (con todas sus palabras propias)."""
    dichas = {_singular(t) for t in _tokens(pregunta)}
    puntaje = []
    for d in documentos:
        propios = _distintivos(d)
        if propios and propios <= dichas and not _prenda_contradice(pregunta, d, propios):
            genericas = sum(_singular(t) in dichas for t in _tokens(d.nombre) if t in NOMBRES_GENERICOS)
            puntaje.append(((len(propios), genericas), d))
    if not puntaje:
        return []
    mejor = max(p for p, _ in puntaje)
    return [d for p, d in puntaje if p == mejor]


def nombre_inexistente(pregunta: str, documentos: list[Documento]) -> bool:
    """'¿De qué tela es el Vestido Marina?': una prenda + un nombre propio que no existe en la tienda."""
    for _, (patron, _) in PRENDAS.items():
        for m in re.finditer(rf"(?i:\b(?:{patron}))\s+(?P<nombre>[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+)", pregunta):
            palabra = normalizar(m.group("nombre"))
            existe = any(
                palabra in _tokens(d.nombre) and re.search(rf"\b({patron})\b", normalizar(d.nombre))
                for d in documentos
            )
            if not existe:
                return True
    return False


def es_pregunta_de_producto(pregunta: str, hay_nombre: bool) -> bool:
    t = re.sub(r"^[^a-z0-9]+", "", normalizar(pregunta))  # sin "¿" ni comillas al principio
    if re.search(BUSCANDO, t):
        return False
    if hay_nombre:  # "¿El Vestido Quequén es de algodón?" (más que solo el nombre)
        return len(_tokens(pregunta)) >= 4 or bool(re.search(PREGUNTA_DE_PRODUCTO, t))
    # sin nombre: tiene que ser una pregunta de verdad, no "pantalón largo" (eso es una búsqueda)
    return bool(re.search(PREGUNTA_DE_PRODUCTO, t)) and bool(re.search(r"\b(que|cuanto|cuanta|como|cual|de que)\b", t))


# --- Leer la ficha -----------------------------------------------------------------------
def oraciones(descripcion: str) -> list[str]:
    salida = []
    for linea in descripcion.splitlines():
        linea = linea.strip().lstrip("-• ").strip()
        if not linea or linea == "|":
            continue
        salida += [o.strip() for o in re.split(r"(?<=[.!?])\s+", linea) if len(o.strip()) > 3]
    return salida


def _es_talle(t: str) -> bool:
    t = normalizar(t)
    return bool(re.fullmatch(r"(xxxl|xxl|xl|xs|s|m|l|\d{1,2}|(talle )?unico)", t))


def _es_unico(por_talle: dict[str, str]) -> bool:
    """Tabla de una sola columna "TALLE ÚNICO": no hay que elegir talle."""
    return len(por_talle) == 1 and "unico" in normalizar(next(iter(por_talle)))


def _valores(por_talle: dict[str, str]) -> str:
    return next(iter(por_talle.values())) if _es_unico(por_talle) else ", ".join(f"{k} {v}" for k, v in por_talle.items())


def tablas(d: Documento) -> list[Medida]:
    """Medidas de la ficha: tabla propia, tabla pegada en la descripción o líneas 'Largo: 45cm'."""
    medidas: list[Medida] = []
    talles: list[str] = []
    etiquetas: list[str] = []  # tabla de costado: los talles van en las filas
    de_costado: dict[str, dict[str, str]] = {}
    for linea in d.medidas.splitlines():
        celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
        if len(celdas) < 2 or not celdas[0]:
            continue
        if re.match(r"(talle|en cm|medidas|info)", celdas[0].lower()):
            encabezado = [c for c in celdas[1:] if c]
            if encabezado and all(_es_talle(c) for c in encabezado):
                talles = encabezado
            else:
                etiquetas = encabezado
            continue
        if etiquetas and _es_talle(celdas[0]):
            for etiqueta, valor in zip(etiquetas, celdas[1:]):
                de_costado.setdefault(etiqueta.capitalize(), {})[celdas[0]] = valor
        elif talles and len(celdas) - 1 >= len(talles):
            medidas.append(Medida(celdas[0], dict(zip(talles, celdas[1:]))))
    medidas += [Medida(etiqueta, por_talle) for etiqueta, por_talle in de_costado.items()]
    if medidas:
        return medidas
    # líneas "-Talle S: Ancho 52 cm, largo 55 cm."
    por_etiqueta: dict[str, dict[str, str]] = {}
    for linea in d.descripcion.splitlines():
        m = re.match(r"^\s*-?\s*Talle\s+(\w+)\s*:\s*(.+)$", linea, re.I)
        for etiqueta, valor in re.findall(r"([A-Za-zÁ-ú][\wÁ-ú ]*?)\s+(\d+(?:[.,]\d+)?\s*cm)", m.group(2)) if m else []:
            por_etiqueta.setdefault(etiqueta.strip().capitalize(), {})[m.group(1)] = valor
    if por_etiqueta:
        return [Medida(e, v) for e, v in por_etiqueta.items()]
    # tabla pegada en la descripción: "Cintura | Cadera | Largo | M | 39 cm | 63 cm | 106 cm ..."
    fichas = [t.strip() for t in re.split(r"[\n|]", d.descripcion) if t.strip()]
    for j, t in enumerate(fichas):
        if _es_talle(t) and j + 1 < len(fichas) and re.match(r"\d", fichas[j + 1]):
            atras = j
            while atras > 0 and not re.match(r"medidas?", fichas[atras - 1].lower()) and not fichas[atras - 1].endswith((".", ":")):
                atras -= 1
            etiquetas = fichas[atras:j]
            n = len(etiquetas)
            filas, k = {}, j
            while k + n < len(fichas) + 0 and _es_talle(fichas[k]):
                filas[fichas[k]] = fichas[k + 1:k + 1 + n]
                k += 1 + n
            if n and filas:
                return [Medida(e, {talle: v[i] for talle, v in filas.items() if i < len(v)}) for i, e in enumerate(etiquetas)]
    for linea in d.descripcion.splitlines():
        m = re.match(r"^\s*([A-Za-zÁ-ú ]{3,25}):\s*(\d+(?:[.,]\d+)?\s*cm)\s*$", linea)
        if m:
            medidas.append(Medida(m.group(1).strip(), valor=m.group(2)))
    return medidas


@dataclass(frozen=True)
class Contestacion:
    producto: Documento
    texto: str  # lo que se muestra
    tiene_dato: bool


def _talle_pedido(pregunta: str) -> str:
    m = re.search(TALLE, normalizar(pregunta))
    return (m.group(1) or m.group(2)).upper() if m else ""


def _medida(d: Documento, pregunta: str) -> Contestacion:
    t = normalizar(pregunta)
    medidas = tablas(d)
    if not medidas:
        return Contestacion(d, f"No tengo las medidas de {d.nombre}.", False)
    pedidas = [patron for palabra, patron in DIMENSIONES.items() if re.search(rf"\b{palabra}\b", t)]
    especificas = [p for p in pedidas if p != "contorno"]
    elegidas = [m for m in medidas if any(re.search(p, normalizar(m.nombre)) for p in (especificas or pedidas))]
    if not pedidas:  # "¿qué medidas tiene?": todas las que trae la ficha
        elegidas = medidas
    if not elegidas:
        return Contestacion(d, f"No tengo ese dato de {d.nombre}.", False)
    talle = _talle_pedido(pregunta)
    renglones = []
    for m in elegidas:
        if not m.por_talle:
            renglones.append(f"{m.nombre}: {m.valor}")
        elif talle or _es_unico(m.por_talle):
            valor = next((v for k, v in m.por_talle.items() if k.upper() == talle), None)
            if valor is None and _es_unico(m.por_talle):  # talle único: vale para cualquier pedido
                renglones.append(f"{m.nombre} (talle único): {_valores(m.por_talle)}")
                continue
            if valor is None:
                return Contestacion(d, f"No tengo medidas del talle {talle} de {d.nombre}. "
                                       f"La tabla tiene: {', '.join(m.por_talle)}.", False)
            renglones.append(f"{m.nombre}, talle {talle}: {valor}")
        else:
            renglones.append(f"{m.nombre}: " + _valores(m.por_talle))
    return Contestacion(d, f"{d.nombre} - " + "; ".join(renglones) + ".", True)


def _ajuste(d: Documento) -> Contestacion:
    medidas = tablas(d)
    consejo = next((o for o in oraciones(d.descripcion) if re.search(r"consejo|calce|ajuste|compar", normalizar(o))), "")
    partes = []
    for m in medidas:
        partes.append(f"{m.nombre}: " + (_valores(m.por_talle) if m.por_talle else m.valor))
    if not partes and not consejo:
        return Contestacion(d, f"No tengo medidas de {d.nombre} para decirte cómo te queda.", False)
    texto = f"{d.nombre} - " + "; ".join(partes) + "." if partes else f"{d.nombre}:"
    if consejo:
        texto += f" {consejo}"
    return Contestacion(d, texto, True)


def _texto(d: Documento, pregunta: str, nombres: set[str]) -> Contestacion:
    t = normalizar(pregunta)
    todas = oraciones(d.descripcion)
    claves = [x for x in _tokens(pregunta) if x not in PALABRAS_SUELTAS and len(x) >= 4
              and _singular(x) not in nombres and x not in NOMBRES_GENERICOS]
    puntaje: list[tuple[int, int, str]] = []
    for i, o in enumerate(todas):
        tokens = set(_tokens(o))
        exactas = sum(k in tokens for k in claves)
        parecidas = sum(any(x.startswith(k[:5]) for x in tokens) for k in claves)
        puntaje.append((exactas * 2 + parecidas, i, o))
    elegidas = [p for p in sorted(puntaje, key=lambda p: (-p[0], p[1])) if p[0] > 0][:2]
    if re.search(COMPOSICION, t):  # "¿qué tela es?": la frase de composición o de confección
        tela = [(9, i, o) for i, o in enumerate(todas)
                if re.search(r"composicion|confeccion|%|tela|tejido", normalizar(o))]
        if not tela:
            tela = [(9, i, o) for i, o in enumerate(todas) if re.search(MATERIAL_CONOCIDO, normalizar(o))]
        elegidas = (tela[:2] or elegidas)[:2]
    if not elegidas:
        return Contestacion(d, f"No tengo ese dato de {d.nombre}.", False)
    elegidas.sort(key=lambda p: p[1])
    return Contestacion(d, f"{d.nombre}: " + " ".join(f"«{o}»" for _, _, o in elegidas), True)


ORDEN_TALLES = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "XXXL"]


def _clave_talle(t: str):
    return (0, ORDEN_TALLES.index(t.upper())) if t.upper() in ORDEN_TALLES else (1, int(t) if t.isdigit() else 99, t)


def _disponible(d: Documento, t: str) -> Contestacion:
    """Colores o talles con stock (las variantes de la ficha solo incluyen lo que hay)."""
    if re.search(DISPONIBLE_TALLE, t):
        talles = sorted({v["talle"] for v in d.variantes if v["talle"]}, key=_clave_talle)
        if not talles:
            return Contestacion(d, f"No tengo los talles de {d.nombre}.", False)
        return Contestacion(d, f"{d.nombre} - talles disponibles: {', '.join(talles)}.", True)
    colores = sorted({v["color"].title() for v in d.variantes if v["color"]})
    if not colores:
        return Contestacion(d, f"No tengo los colores de {d.nombre}.", False)
    return Contestacion(d, f"{d.nombre} - colores disponibles: {', '.join(colores)}.", True)


def contestar(pregunta: str, productos: list[Documento]) -> list[Contestacion]:
    nombres = {_singular(t) for d in productos for t in _tokens(d.nombre)}
    t = normalizar(pregunta)
    salida = []
    for d in productos:
        if re.search(DISPONIBLE_COLOR, t) or re.search(DISPONIBLE_TALLE, t):
            salida.append(_disponible(d, t))
        elif re.search(AJUSTE, t):
            salida.append(_ajuste(d))
        elif re.search(MEDIDA, t) and not re.search(COMPOSICION, t):
            salida.append(_medida(d, pregunta))
        else:
            salida.append(_texto(d, pregunta, nombres))
    return salida
