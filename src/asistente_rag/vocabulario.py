"""Detecta cuando piden un producto que la tienda no tiene porque la palabra no existe en el catálogo.

La búsqueda por significado siempre devuelve algo, aunque pidan "perfumes". Acá se mira solo el
sustantivo que acompaña a "tenés / hay / vendés / venden": si no aparece en ninguna ficha ni es una
prenda conocida, la respuesta es "no tenemos ese producto". Es una regla chica y conservadora: ante la
duda, no interviene.
"""

from __future__ import annotations

import re

from asistente_rag.documentos import Documento
from asistente_rag.filtros import COLORES, PRENDAS, normalizar

# Palabras que pueden seguir a "tenés" sin ser un producto.
NO_PRODUCTO = {
    "algo", "alguna", "algun", "algunos", "algunas", "otra", "otro", "otras", "otros", "mas", "mucho", "muchas",
    "poco", "pocas", "todo", "toda", "nada", "ropa", "prenda", "prendas", "producto", "productos", "cosas", "cosa",
    "opcion", "opciones", "modelo", "modelos", "talle", "talles", "color", "colores", "stock", "oferta", "ofertas",
    "descuento", "descuentos", "promo", "promos", "novedad", "novedades", "disponible", "disponibles", "similar",
    "parecido", "parecida", "mismo", "misma", "algo", "esto", "eso", "lo", "la", "el", "los", "las", "un", "una",
    "uno", "unos", "unas", "que", "como", "cuando", "donde", "para", "con", "sin", "por", "de", "del", "en", "a",
    "al", "y", "o", "si", "no", "se", "te", "me", "hoy", "ahora", "tambien", "tenes", "tienen", "hay", "vendes",
    "venden", "cuanto", "cuantos", "cual", "cuales", "buenas", "hola", "gracias", "talla", "tallas", "size", "menor", "mayor", "menos", "hasta", "maximo",
    "barato", "barata", "baratos", "baratas", "economico", "economica", "caro", "cara", "nuevo", "nueva", "nuevos", "nuevas",
    "lindo", "linda", "lindos", "lindas", "bueno", "buena", "buen", "otro", "tipo", "forma", "manera", "stock",
}
VERBO = r"(?:tenes|tienen|tienes|hay|vendes|venden|manejan|manejas|trabajan con|trabajas con|busco|buscando|quiero|quisiera|necesito|ver)"
ANTES = re.compile(r"\b([a-z]+)\s+(?:tenes|tienen|tienes|vendes|venden|hay)\b")
DESPUES = re.compile(rf"\b{VERBO}\s+(?:(?:algun[oa]?s?|un[oa]?s?|el|la|los|las|mas|otr[oa]s?)\s+)*(?:(?:ropa|prendas?|cosas)\s+(?:de\s+)?)?([a-z]+)\b")
AMBIGUAS = {"media", "medio", "cana", "oportunidad"}  # palabras de nombres de productos que no son productos


def _raiz(palabra: str) -> str:
    for sufijo in ("es", "s"):
        if palabra.endswith(sufijo) and len(palabra) - len(sufijo) >= 4:
            return palabra[: -len(sufijo)]
    return palabra


def conocidas(documentos: list[Documento]) -> set[str]:
    palabras: set[str] = set()
    for d in documentos:
        palabras |= {_raiz(t) for t in re.findall(r"[a-z]+", normalizar(f"{d.nombre} {d.categoria} {d.descripcion}"))}
    palabras -= AMBIGUAS
    for patron, _ in PRENDAS.values():
        palabras |= {_raiz(t) for t in re.findall(r"[a-z]+", normalizar(patron))}
    palabras |= {_raiz(c) for c in COLORES}
    return palabras


def producto_desconocido(pregunta: str, vocabulario: set[str]) -> str:
    """El sustantivo pedido si la tienda no lo conoce ("perfumes"), o "" si no hay nada raro."""
    t = normalizar(pregunta)
    for patron in (ANTES, DESPUES):
        for m in patron.finditer(t):
            palabra = m.group(1)
            if len(palabra) < 4 or palabra in NO_PRODUCTO or (len(palabra) >= 6 and re.search(r"(ar|er|ir)$", palabra)):  # "ir a trabajar": un verbo no es un producto
                continue
            if any(re.search(rf"\b{c}", palabra) for c in COLORES):  # "roja", "negras": es un color, no un producto
                continue
            if _raiz(palabra) not in vocabulario and palabra not in vocabulario:
                return palabra
    return ""
