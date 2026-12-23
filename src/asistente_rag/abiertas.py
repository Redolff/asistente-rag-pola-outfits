"""Preguntas abiertas: "¿qué me recomendás para una boda?", "¿qué combina con un pantalón negro?".

Acá no hay una respuesta que se pueda filtrar: hay que elegir y explicar. El código detecta el tipo de
pregunta y arma la lista de candidatos (siempre productos reales de la tienda); después el modelo
elige entre ellos y redacta (`respuesta_modelo.py`). Sin modelo, se muestran los candidatos mejor ordenados.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from asistente_rag.documentos import Documento
from asistente_rag.filtros import Filtros, PRENDAS, cumple, normalizar

# (patrón de la pregunta, prendas que sirven, cómo se llama la ocasión). El primero que coincide gana.
OCASIONES = [
    (r"\bbod\w+ de dia\b|\bcasamiento de dia\b", ("vestido", "mono", "camisa", "pollera"), "una boda de día"),
    (r"\b(boda|bodas|casamiento|casamientos)\b", ("vestido", "mono", "top", "pollera"), "una boda"),
    (r"\b(boliche|bailar|salir de noche|salir a la noche|para salir|noche)\b",
     ("vestido", "mono", "top", "pantalon", "jean", "pollera", "camisa"), "salir de noche"),
    (r"\b(navidad|nochebuena|fin de ano|ano nuevo|fiesta|fiestas)\b",
     ("vestido", "mono", "top", "camisa", "pollera"), "las fiestas"),
    (r"\b(cena|cenar|cumple|cumpleanos|brunch|amigas|salida|egresados|graduacion|bautismo|comunion)\b",
     ("vestido", "mono", "top", "pollera", "camisa", "pantalon", "jean"), "una salida"),
    (r"\b(oficina|trabajo|reunion|entrevista)\b", ("camisa", "pantalon", "vestido", "chaleco"), "la oficina"),
]
ABRIGOS = ("campera", "chaleco", "trench", "sweater")
PARTES_DE_ARRIBA = ("remera", "musculosa", "camisa", "top", "sweater")
COMBINA_CON = {  # prenda base -> prendas que la acompañan
    "pantalon": PARTES_DE_ARRIBA + ("campera", "chaleco", "trench", "cartera", "tote"),
    "jean": PARTES_DE_ARRIBA + ("campera", "chaleco", "trench", "cartera", "tote"),
    "short": PARTES_DE_ARRIBA + ("campera", "chaleco", "cartera", "tote"),
    "pollera": PARTES_DE_ARRIBA + ("campera", "chaleco", "cartera", "tote"),
    "vestido": ("campera", "chaleco", "trench", "cartera", "tote"),
    "mono": ("campera", "chaleco", "trench", "cartera", "tote"),
    "camisa": ("pantalon", "jean", "pollera", "short") + ("campera", "chaleco", "cartera"),
    "remera": ("pantalon", "jean", "pollera", "short", "campera", "chaleco"),
    "musculosa": ("pantalon", "jean", "pollera", "short", "campera", "chaleco"),
    "top": ("pantalon", "jean", "pollera", "short", "campera", "chaleco"),
    "campera": ("remera", "camisa", "top", "pantalon", "jean", "pollera", "vestido"),
    "chaleco": ("remera", "camisa", "top", "pantalon", "jean", "pollera"),
    "sweater": ("pantalon", "jean", "pollera", "short"),
}
COMBINAR = (r"\b(combin\w+|va(n)? (bien )?con|que (se )?(uso|usa|pone|ponen) con|que va con|"
            r"con que (se )?(uso|usa|va|puedo|pongo)|que (le )?(queda|quedan) (bien )?(a|con))\b")
RECOMENDAR = r"\b(recomend\w+|sugeri\w+|aconsej\w+|que me pongo|que uso)\b"
DEFINIR = r"\bque (es|seria|significa|quiere decir)\b.*\btalle unico\b|\btalle unico\b.*\b(que es|significa)\b"


@dataclass(frozen=True)
class Abierta:
    tipo: str  # "combinar" | "recomendar" | "definir"
    prendas: tuple[str, ...]  # qué prendas pueden ser candidatas ("" = cualquiera)
    etiqueta: str  # "una boda de día", "un pantalón negro"...


def _prendas_en(texto: str) -> list[str]:
    return [p for p, (patron, _) in PRENDAS.items() if re.search(rf"\b({patron})\b", texto)]


def detectar(pregunta: str, filtros: Filtros, base_previa: tuple[str, ...] = ()) -> Abierta | None:
    t = normalizar(pregunta)
    if re.search(DEFINIR, t):
        return Abierta("definir", (), "talle único")
    if re.search(COMBINAR, t):
        corte = re.search(COMBINAR, t)
        antes, despues = t[: corte.start()], t[corte.end():]
        pedidas = _prendas_en(antes)  # "una campera para combinar con un jean": lo que pide va antes
        base = _prendas_en(despues) or list(base_previa)
        # "algo para combinar con un short, alguna musculosa o alguna remera": con el short; musculosa y remera es lo que pide
        arriba = [p for p in base if p in PARTES_DE_ARRIBA]
        abajo = [p for p in base if p not in PARTES_DE_ARRIBA]
        if arriba and abajo and not _prendas_en(antes):
            return Abierta("combinar", tuple(arriba), "combinar con " + " ".join(abajo))
        if pedidas:
            return Abierta("combinar", tuple(pedidas), "combinar con " + (" ".join(base) or "lo anterior"))
        objetivo: list[str] = []
        for b in base:
            objetivo += [p for p in COMBINA_CON.get(b, ()) if p not in objetivo]
        if objetivo:
            return Abierta("combinar", tuple(objetivo), f"combinar con {b}")
        return None
    for patron, prendas, etiqueta in OCASIONES:
        if re.search(patron, t) and not filtros.prendas and not filtros.destacado:
            return Abierta("recomendar", prendas, etiqueta)
    if re.search(RECOMENDAR, t) and not filtros.prendas:
        return Abierta("recomendar", (), "vos")
    return None


def candidatos(abierta: Abierta, documentos: list[Documento], filtros: Filtros) -> list[Documento]:
    """Productos reales que cumplen lo pedido (talle, color, precio), para que el modelo elija."""
    if abierta.tipo == "definir":
        return [d for d in documentos if any("unico" in normalizar(v["talle"]) for v in d.variantes)]
    base = Filtros(prendas=abierta.prendas, colores=(), talle=filtros.talle, precio_max=filtros.precio_max, verano=filtros.verano)
    # el color de "pantalón negro" es de la prenda base, no de lo que se busca
    return [d for d in documentos if cumple(d, base) and not re.search(r"\bbotas?\b", normalizar(d.nombre))]


def variados(ordenados: list[Documento], tope: int = 6, por_prenda: int = 2) -> list[Documento]:
    """Máximo `por_prenda` de cada tipo, para que no sean todos vestidos."""
    elegidos, cuenta = [], {}
    for d in ordenados:
        clave = next((p for p in PRENDAS if p != "accesorio" and re.search(PRENDAS[p][1], normalizar(d.nombre))), d.categoria)
        if cuenta.get(clave, 0) < por_prenda:
            cuenta[clave] = cuenta.get(clave, 0) + 1
            elegidos.append(d)
        if len(elegidos) == tope:
            break
    return elegidos
