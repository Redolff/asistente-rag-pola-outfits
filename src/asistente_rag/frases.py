"""La frase que acompaña a los productos la escribe el código, a partir de lo que se pidió.

Se probó con un modelo de lenguaje y describía mal (llamó "camisetas" a unas camperas).
"""

from __future__ import annotations

from asistente_rag.documentos import formatear_precio
from asistente_rag.filtros import Filtros

PRENDAS = {  # nombre interno: (singular, plural)
    "botas": ("par de botas", "pares de botas"), "cartera": ("cartera", "carteras"),
    "tote": ("bolso tote", "bolsos tote"), "campera": ("campera", "camperas"),
    "trench": ("trench", "trench"), "chaleco": ("chaleco", "chalecos"),
    "pantalon": ("pantalón", "pantalones"), "jean": ("jean", "jeans"),
    "short": ("short", "shorts"), "pollera": ("pollera", "polleras"),
    "vestido": ("vestido", "vestidos"), "mono": ("mono", "monos"),
    "remera": ("remera", "remeras"), "musculosa": ("musculosa", "musculosas"),
    "camisa": ("camisa o blusa", "camisas o blusas"), "top": ("top", "tops"),
    "sweater": ("sweater", "sweaters"), "mochila": ("mochila o bolso", "mochilas o bolsos"),
}
COLORES = {
    "negr": "negro", "blanc": "blanco", "roj": "rojo", "bordo": "bordó", "marron": "marrón",
}
CORTES = {"chupin", "oxford", "palazzo", "sastre", "al cuerpo", "manga larga"}  # van sin "de" adelante


def _unir(partes: list[str]) -> str:
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


def describir(filtros: Filtros, forma: int = 1) -> str:
    """'camperas de jean en blanco con talle M' (forma 0: singular, 1: plural)."""
    if filtros.prendas:
        que = _unir([PRENDAS.get(p, (p, p))[forma] for p in filtros.prendas])
    else:
        que = ("producto", "productos")[forma]
    if filtros.material:
        que += f" {filtros.material}" if filtros.material in CORTES else f" de {filtros.material}"
    if filtros.colores:
        que += " en " + _unir([COLORES.get(c, c) for c in filtros.colores])
    if filtros.claro:
        que += " en tonos claros"
    if filtros.oscuro:
        que += " en tonos oscuros"
    if filtros.talle:
        que += f" con talle {filtros.talle.upper()}"
    if filtros.precio_max:
        que += f" hasta {formatear_precio(filtros.precio_max)}"
    return que


def frase(filtros: Filtros, mostrados: int, total: int) -> str:
    """'Encontré 3 camperas de jean:' / 'Te muestro 4 de 11 remeras en blanco:'."""
    concreto = any(
        (filtros.prendas, filtros.colores, filtros.material, filtros.talle,
         filtros.precio_max, filtros.oscuro, filtros.claro)
    )
    if filtros.caro:
        return "Lo más caro que tenemos" + (f" en {describir(filtros)}:" if concreto else ":")
    if filtros.barato:
        return "Lo más económico que tenemos" + (f" en {describir(filtros)}:" if concreto else ":")
    if not concreto:  # solo búsqueda por significado: no prometer que cumple algo
        return "Esto es lo más parecido que encontré:"
    que = describir(filtros, 0 if total == 1 else 1)
    if total > mostrados:
        return f"Te muestro {mostrados} de {total} {que}:"
    return f"Encontré {total} {que}:"
