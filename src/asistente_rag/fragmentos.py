"""Parte cada documento en fragmentos que el modelo de embeddings puede leer enteros.

Estrategia: **por secciones del producto** (descripción, medidas, disponibilidad).
Cada fragmento repite nombre y categoría para no perder el contexto. Si una sección
no entra en el límite, se parte entre líneas; una línea demasiado larga, entre
oraciones (y como último recurso, entre palabras).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass

from asistente_rag.documentos import Documento

MAX_TOKENS = 128  # límite de paraphrase-multilingual-MiniLM-L12-v2

ContadorTokens = Callable[[str], int]


@dataclass(frozen=True)
class Fragmento:
    id_producto: int  # con esto se vuelve al documento para citarlo
    seccion: str
    numero: int
    texto: str

    def a_dict(self) -> dict:
        return asdict(self)


def _partir_linea(linea: str, entra: Callable[[str], bool]) -> list[str]:
    """Trozos de una línea que entran: por oraciones y, si no alcanza, por palabras."""
    if entra(linea):
        return [linea]
    piezas: list[str] = []
    for oracion in re.split(r"(?<=[.!?])\s+", linea):
        if entra(oracion):
            piezas.append(oracion)
        else:
            piezas.extend(_agrupar(oracion.split(), entra, " "))
    return piezas


def _agrupar(piezas: list[str], entra: Callable[[str], bool], union: str) -> list[str]:
    """Junta piezas seguidas mientras el resultado siga entrando."""
    grupos: list[str] = []
    for pieza in piezas:
        if grupos and entra(grupos[-1] + union + pieza):
            grupos[-1] += union + pieza
        else:
            grupos.append(pieza)
    return grupos


def fragmentar(
    documento: Documento, contar: ContadorTokens, max_tokens: int = MAX_TOKENS
) -> list[Fragmento]:
    encabezado = documento.nombre + "."
    if documento.categoria:
        encabezado += f" Categoría: {documento.categoria}."

    secciones = {
        "descripcion": documento.descripcion,
        "medidas": documento.medidas,
        "disponibilidad": documento.disponibilidad,
    }
    fragmentos: list[Fragmento] = []
    for seccion, contenido in secciones.items():
        lineas = contenido.splitlines()
        if not lineas:
            continue
        fijo = encabezado
        # En una tabla, la primera fila (los talles) se repite: sin ella los números no significan nada.
        if seccion == "medidas" and len(lineas) > 1:
            fijo += "\n" + lineas.pop(0)

        def entra(cuerpo: str) -> bool:
            return contar(f"{fijo}\n{cuerpo}") <= max_tokens

        piezas = [pieza for linea in lineas for pieza in _partir_linea(linea, entra)]
        for numero, cuerpo in enumerate(_agrupar(piezas, entra, "\n")):
            fragmentos.append(Fragmento(documento.id, seccion, numero, f"{fijo}\n{cuerpo}"))
    return fragmentos
