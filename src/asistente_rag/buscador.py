"""Une las dos búsquedas: primero filtros exactos, después orden por significado."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from asistente_rag.documentos import Documento
from asistente_rag.filtros import Filtros, cumple, extraer
from asistente_rag.indice import IndiceNumpy, Resultado

NO_HAY_PRODUCTO = "No tenemos ese producto en la tienda aún"
NO_HAY_DATO = "No tengo ese dato"
NO_HAY_OFERTA = "No hay productos de ese tipo en oferta. Estos son los que hay"
NO_HAY_DESTACADOS = "No hay productos destacados. Estos son los que hay"


@dataclass(frozen=True)
class Respuesta:
    resultados: list[Resultado]
    mensaje: str = ""
    total: int = 0  # cuántos productos pasaron los filtros (se muestran hasta k)


def buscar(
    pregunta: str,
    vector: np.ndarray,
    indice: IndiceNumpy,
    documentos: list[Documento],
    k: int = 4,
    filtros: Filtros | None = None,
) -> Respuesta:
    """Sin `filtros`, se sacan de la pregunta con las reglas."""
    filtros = filtros or extraer(pregunta)
    if filtros.sin_dato and filtros.destacado:  # "destacados para Navidad": el catálogo no marca destacados
        return Respuesta([], "No hay productos destacados por el momento")
    if filtros.sin_dato:
        return Respuesta([], NO_HAY_DATO)
    # "¿Qué hay en oferta o destacado?" sin pedir nada concreto: no se muestran productos
    # al azar. El catálogo no marca destacados, así que de eso nunca hay.
    concreto = any(
        (filtros.prendas, filtros.colores, filtros.material, filtros.talle, filtros.precio_max)
    )
    hay_oferta = any(v["oferta"] for d in documentos for v in d.variantes)
    if not concreto and (filtros.destacado or (filtros.oferta and not hay_oferta)):
        if filtros.destacado and filtros.oferta and not hay_oferta:
            return Respuesta([], "No hay productos destacados ni en oferta por el momento")
        if filtros.destacado:
            return Respuesta([], "No hay productos destacados por el momento")
        return Respuesta([], "No hay productos en oferta por el momento")
    candidatos = [d for d in documentos if cumple(d, filtros)]
    mensaje = ""
    if filtros.oferta:
        en_oferta = [d for d in candidatos if any(v["oferta"] for v in d.variantes)]
        if en_oferta:
            candidatos = en_oferta
        else:
            mensaje = NO_HAY_OFERTA
    if not candidatos:
        return Respuesta([], NO_HAY_PRODUCTO)
    if filtros.destacado and not mensaje:
        mensaje = NO_HAY_DESTACADOS
    permitidos = {d.id for d in candidatos}
    return Respuesta(indice.buscar_productos(vector, k, permitidos), mensaje, len(candidatos))
