"""Condiciones exactas que se sacan de la pregunta con reglas, antes de buscar por significado.

Los embeddings no entienden "talle 44" ni "menos de 40 mil": eso se resuelve con los datos.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from asistente_rag.documentos import Documento

# Prenda que se menciona -> (palabra en la pregunta, cómo reconocerla en el catálogo).
# Se mira el nombre del producto porque las categorías de la tienda mezclan cosas
# (polleras dentro de Pantalones, monos dentro de Vestidos, botas sin categoría).
PRENDAS: dict[str, tuple[str, str]] = {
    "botas": (r"botas?", r"\bbotas?\b"),
    "cartera": (r"carteras?|bolsos?", r"categoria:carteras"),
    "tote": (r"tot+es?", r"\btote\b"),
    "campera": (r"camperas?|abrigos?|jackets?", r"categoria:camperas"),
    "trench": (r"trench(es)?", r"\btrench\b"),
    "chaleco": (r"chalecos?", r"\bchaleco"),
    "pantalon": (r"pantalon(es)?", r"\b(pantalon|jean)"),
    "jean": (r"jeans?", r"\bjean\b"),
    "short": (r"shorts?", r"\bshort"),
    "pollera": (r"polleras?|faldas?", r"\bpollera"),
    "vestido": (r"vestidos?", r"\bvestido"),
    "mono": (r"monos?|enteritos?", r"\bmono\b"),
    "remera": (r"remeras?|chombas?", r"\b(remera|chomba|musculosa)"),  # las musculosas son remeras
    "musculosa": (r"musculosas?", r"\bmusculosa"),
    "camisa": (r"camisas?|blusas?", r"\b(camisa|blusa)"),
    "top": (r"tops?", r"\btop\b"),
    "sweater": (r"sweaters?|sueter(es)?|pulover(es)?|buzos?", r"\b(sweater|buzo)"),
    # Cosas que una clienta puede pedir y hoy no aparecen en el catálogo.
    "malla": (r"mallas?|bikinis?|trajes? de ban[oa]", r"\b(malla|bikini)"),
    "calzado": (r"zapatillas?|zapatos?|sandalias?", r"\b(zapatilla|zapato|sandalia)"),
    "mochila": (r"mochilas?", r"\b(mochila|bag)\b"),  # criterio de la tienda: "Bag" cuenta
    "accesorio": (r"cintos?|cinturon(es)?|gorr[ao]s?|bufandas?|medias", r"\b(cinto|cinturon|gorr|bufanda)"),
}
COLORES: dict[str, str] = {  # raíz en la pregunta -> cómo aparece en el catálogo
    "negr": r"negr|black", "blanc": r"blanc|white", "azul": r"azul|blue", "roj": r"roj",
    "verde": r"verde", "beige": r"beige", "bordo": r"bordo", "camel": r"camel",
    "chocolate": r"chocolate|marron", "marron": r"chocolate|marron", "gris": r"gris",
    "arena": r"arena", "celeste": r"celeste", "crudo": r"crudo", "naranja": r"naranja",
}
OSCUROS = r"negr|black|chocolate|bordo|marino|oscur"
CLAROS = r"blanc|white|beige|arena|crudo|natural|celeste|vison|\bclar"
MATERIALES: dict[str, str] = {
    "lino": r"\blino\b",
    "ecocuero": r"eco ?cuero",
    "algodon": r"algodon",
    # Cortes que se piden por nombre: si ningún producto lo dice, no lo tenemos.
    "chupin": r"chupin",
    "oxford": r"oxford",
    "palazzo": r"palazzo",
    "sastre": r"sastre",
    # "ni muy ajustado" o "adaptación al cuerpo" no son una prenda al cuerpo.
    "al cuerpo": r"(?<!no )(?<!no sea )(?<!sin )(?<!ni muy )\b(ajustad[oa]s?|entallad[oa]s?|cenid[oa]s?)\b|(?<!adaptacion )\bal cuerpo\b",
    "manga larga": r"\bmangas? largas?\b",
    # "de jean" / "en denim": no alcanza con "combinala con un jean".
    "jean": r"\b(de|en) (jean|denim)\b",
}
SIN_DATO = (  # temas que el catálogo de productos no responde
    r"\b(envios?|envias|envian|enviar|enviamos|llega|llegan|pedidos?|entregas?|retiro|cuotas|pagos?|"
    r"pagar|pagando|tarjetas?|efectivo|transferencia|devolucion(es)?|cambios?|cambiar|"
    r"horarios?|local|direccion|ubicacion|donde (queda|estan))\b"
)
# Lo que la tienda no vende o no maneja: se avisa en vez de mostrar otra cosa (criterio de Fede, 23/12/2026).
# Cosas que se piden seguido y la tienda no vende (ropa de mujer: sin ropa interior, hombre ni niños).
NO_VENDIDO = (r"\b(ropa interior|lenceria|corpinos?|soutien|bombachas?|calzones?|boxers?|pijamas?|camisones?|"
              r"medias|bufandas?|gorros?|guantes|paraguas|lentes|anteojos|perfumes?|joyas?|aros|collares?|"
              r"pulseras?|relojes?|billeteras?|sombreros?|embarazad[ao]s?|maternidad|bolsos? de viaje|valijas?|equipaje|de novia|novias?|disfraz(es)?|uniformes?|ropa deportiva|"
              r"ropa de (hombre|caballero|varon|nene|nena|nenes|chicos?)|para (hombres?|caballeros?|varones|nenes|ninos|ninas))\b")
BEBE = r"\b(bebes?|bebas?|recien nacid[oa]s?)\b"
MARCAS = (r"\b(calvin klein|nike|adidas|puma|zara|levis?|tommy|gucci|prada|lacoste|h&m|mango|"
          r"rapsodia|cuesta blanca|kosiuko|mimo|marca|marcas)\b")
ESTAMPADO = r"estamp|print|floral|flores|rayas|lunares|animal|cuadros|tropical"
CARO = r"\bmas (caro|cara|caros|caras|costos[oa]s?)\b|\bmas cost\w+\b"
BARATO = r"\b(economic[oa]s?|barat[oa]s?|accesibles?|bajo precio|precio bajo|menos caro)\b"
OCASION_FIESTA = r"\b(fiesta|casamiento|cumple(anos)? de 15)\b"


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para que 'pantalón' y 'pantalon' sean lo mismo."""
    descompuesto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


@dataclass(frozen=True)
class Filtros:
    prendas: tuple[str, ...] = ()
    colores: tuple[str, ...] = ()
    material: str = ""
    talle: str = ""
    precio_max: float = 0.0
    oscuro: bool = False
    claro: bool = False
    oferta: bool = False
    sin_dato: bool = False
    destacado: bool = False
    bebe: bool = False
    no_vendido: bool = False
    marca: bool = False
    estampado: bool = False
    barato: bool = False
    verano: bool = False
    caro: bool = False
    ropa: bool = False  # pidió "ropa" o "prendas": sin carteras ni botas


def extraer(pregunta: str) -> Filtros:
    texto = normalizar(pregunta)
    prendas = tuple(p for p, (patron, _) in PRENDAS.items() if re.search(rf"\b({patron})\b", texto))
    if "tote" in prendas:  # "mochila tote": manda lo más específico
        prendas = tuple(p for p in prendas if p not in ("mochila", "cartera"))
    material = next((m for m, p in MATERIALES.items() if m != "jean" and re.search(p, texto)), "")
    # "campera de jean" es una campera (de ese material), no "camperas y además jeans".
    if re.search(r"\bde (jeans?|denim)\b", texto) and set(prendas) - {"jean"}:
        prendas = tuple(p for p in prendas if p != "jean")
        material = "jean"
    # "remera musculosa" pide una musculosa; "remeras y musculosas" pide las dos.
    if re.search(r"\bremeras? musculosas?\b", texto):
        prendas = tuple(p for p in prendas if p != "remera")
    if not prendas and re.search(r"\baccesorios?\b", texto):  # los accesorios de la tienda son las carteras
        prendas = ("cartera",)
    if not prendas and re.search(OCASION_FIESTA, texto):
        prendas = ("vestido", "mono")  # criterio de la tienda para fiestas

    precio = re.search(r"(?:menos de|menor a|menores a|menor que|menos que|hasta|maximo|por debajo de|debajo de|no mas de)\s*\$?\s*([\d.]+)\s*(mil|lucas|k\b)?", texto)
    precio_max = 0.0
    if precio:
        precio_max = float(precio.group(1).replace(".", "")) * (1000 if precio.group(2) else 1)
    talle = re.search(r"\btalle\s+(\w+)", texto)

    return Filtros(
        prendas=prendas,
        colores=tuple(c for c in COLORES if re.search(rf"\b{c}(o|a|os|as|es|s)?\b", texto)),
        material=material,
        talle=talle.group(1) if talle else "",
        precio_max=precio_max,
        oscuro=bool(re.search(r"\boscur[oa]s?\b", texto)),
        claro=bool(re.search(r"\bclar(o|a|os|as|ito|ita)\b", texto)),
        oferta=bool(re.search(r"\b(ofertas?|rebajas?|descuentos?|promo)\b", texto)),
        sin_dato=bool(re.search(SIN_DATO, texto)),
        destacado=bool(re.search(r"\bdestacad[oa]s?\b", texto)),
        bebe=bool(re.search(BEBE, texto)),
        no_vendido=bool(re.search(NO_VENDIDO, texto)),
        marca=bool(re.search(MARCAS, texto)),
        estampado=bool(re.search(r"\bestampad[oa]s?\b|\bprint\b|\bflorid[oa]s?\b", texto)),
        barato=bool(re.search(BARATO, texto)),
        verano=bool(re.search(r"\b(verano|veraniego|veraniega|calor)\b", texto)),
        caro=bool(re.search(CARO, texto)),
        ropa=bool(re.search(r"\b(ropa|prendas?)\b", texto)),
    )


def _es_prenda(documento: Documento, prenda: str) -> bool:
    patron = PRENDAS[prenda][1]
    if patron.startswith("categoria:"):
        return normalizar(documento.categoria) == patron.removeprefix("categoria:")
    if re.search(patron, normalizar(documento.nombre)):
        return True
    # Hay musculosas que se llaman "Remera ..." y solo la descripción lo dice.
    if prenda == "musculosa" and _es_prenda(documento, "remera"):
        return bool(re.search(patron, normalizar(documento.descripcion)))
    return False


def cumple(documento: Documento, f: Filtros) -> bool:
    """True si el producto tiene al menos una variante que cumple todo a la vez."""
    if f.prendas and not any(_es_prenda(documento, p) for p in f.prendas):
        return False
    if f.verano and not f.prendas and any(_es_prenda(documento, p) for p in ("campera", "chaleco", "trench", "sweater", "botas")):
        return False  # "algo para el verano" sin prenda: no se ofrece abrigo
    if f.ropa and not f.prendas and any(_es_prenda(documento, p) for p in ("cartera", "botas")):
        return False
    if f.material:
        texto = normalizar(f"{documento.nombre} {documento.descripcion}")
        # Un producto que se llama "Jean ..." es de jean aunque la descripción no lo repita.
        es_jean_por_nombre = f.material == "jean" and _es_prenda(documento, "jean")
        if not es_jean_por_nombre and not re.search(MATERIALES[f.material], texto):
            return False

    def variante_cumple(v: dict) -> bool:
        # Algunos productos no cargan el color como variante y lo dicen en el nombre.
        color = normalizar(v["color"] or documento.nombre)
        return (
            all(re.search(COLORES[c], color) for c in f.colores)
            and (not f.oscuro or bool(re.search(OSCUROS, color)))
            and (
                not f.claro
                or bool(re.search(CLAROS, color))
                or "azul clar" in normalizar(documento.descripcion)
            )
            and (not f.talle or normalizar(v["talle"]) == f.talle)
            and (not f.precio_max or v["precio"] <= f.precio_max)
        )

    return any(variante_cumple(v) for v in documento.variantes)
