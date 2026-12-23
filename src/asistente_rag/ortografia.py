"""Corrige errores de tipeo en las palabras que el asistente entiende ("cmpera" -> "campera").

Solo cambia una palabra que NO existe en el catálogo y se parece mucho a una prenda, color o palabra
de pedido conocida. Ante la duda, la deja como está.
"""

from __future__ import annotations

import difflib
import re

from asistente_rag.documentos import Documento
from asistente_rag.filtros import COLORES, PRENDAS, normalizar
from asistente_rag.vocabulario import _raiz

PEDIDOS = {"talle", "talles", "tenes", "tienen", "busco", "quiero", "vestidos", "pantalones", "camperas", "remeras",
           "blusas", "camisas", "polleras", "carteras", "zapatos", "zapatillas", "oferta", "barato", "economico"}


def palabras_validas(documentos: list[Documento]) -> set[str]:
    validas = set(PEDIDOS)
    for patron, _ in PRENDAS.values():
        validas |= {w for w in re.findall(r"[a-z]{4,}", normalizar(patron))}
    validas |= {w[:-1] for w in validas if w.endswith("s") and len(w) > 5}  # "vestidos" -> también "vestido"
    for raiz in COLORES:  # "blanc" -> blanco, blanca, blancos, blancas
        validas |= {raiz + s for s in ("o", "a", "os", "as")}
    for d in documentos:
        for v in d.variantes:
            validas |= {w for w in re.findall(r"[a-z]{4,}", normalizar(v["color"]))}
    return validas


def corregir(pregunta: str, validas: set[str], conocidas: set[str]) -> str:
    """Cambia cada palabra desconocida y larga por la prenda/color más parecido (parecido >= 0,85)."""
    def cambiar(m: re.Match) -> str:
        palabra = m.group(0)
        n = normalizar(palabra)
        if len(n) < 6 or n in validas or n in conocidas or _raiz(n) in conocidas:
            return palabra
        parecida = difflib.get_close_matches(n, validas, n=1, cutoff=0.85)
        if not parecida:  # letras cambiadas de lugar ("blnaca" por "blanca"), misma primera letra
            parecida = [v for v in validas if len(v) == len(n) and v[0] == n[0] and sorted(v) == sorted(n)][:1]
        return parecida[0] if parecida else palabra
    return re.sub(r"[A-Za-zÁ-úñÑ]+", cambiar, pregunta)
