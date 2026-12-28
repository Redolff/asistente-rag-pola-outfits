"""Une las dos búsquedas: primero filtros exactos, después orden por significado."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

import numpy as np

from asistente_rag.documentos import Documento, formatear_precio
from asistente_rag.frases import CORTES, describir
from asistente_rag.filtros import ESTAMPADO, Filtros, _es_prenda, cumple, extraer, normalizar
from asistente_rag.indice import IndiceNumpy, Resultado
from asistente_rag.vocabulario import producto_desconocido

NO_HAY_PRODUCTO = "No tenemos ese producto en la tienda aún"
NO_HAY_DATO = "No tengo ese dato"
NO_HAY_MARCA = "No manejamos esa marca"
NO_HAY_BEBE = "No tenemos ropa de bebé en la tienda aún"
NO_HAY_ESTAMPADO = "No tenemos ese estampado. Estos son los que hay"
NO_HAY_OFERTA = "No hay productos de ese tipo en oferta. Estos son los que hay"
NO_HAY_DESTACADOS = "No hay productos destacados. Estos son los que hay"


@dataclass(frozen=True)
class Respuesta:
    resultados: list[Resultado]
    mensaje: str = ""
    total: int = 0  # cuántos productos pasaron los filtros (se muestran hasta k)


_ORDEN_TALLES = ["xxs", "xs", "s", "m", "l", "xl", "xxl", "xxxl", "unico"]


def _orden_talle(t: str) -> tuple:
    n = normalizar(t)
    if n in _ORDEN_TALLES:
        return (0, _ORDEN_TALLES.index(n), "")
    return (1, int(n) if n.isdigit() else 0, n)


def _repartir(ordenados: list[Resultado], documentos: dict, prendas: tuple[str, ...], k: int) -> list[Resultado]:
    """Los k mejores alternando prendas, para que una sola no se lleve todos los lugares."""
    colas = [[r for r in ordenados if _es_prenda(documentos[r.fragmento.id_producto], p)] for p in prendas]
    elegidos: list[Resultado] = []
    while len(elegidos) < k and any(colas):
        for cola in colas:
            while cola and cola[0] in elegidos:  # un producto puede ser de dos prendas
                cola.pop(0)
            if cola and len(elegidos) < k:
                elegidos.append(cola.pop(0))
    return elegidos


def buscar(
    pregunta: str,
    vector: np.ndarray,
    indice: IndiceNumpy,
    documentos: list[Documento],
    k: int = 4,
    filtros: Filtros | None = None,
    vocabulario: set[str] | None = None,
) -> Respuesta:
    """Sin `filtros`, se sacan de la pregunta con las reglas."""
    filtros = filtros or extraer(pregunta)
    if filtros.marca:
        return Respuesta([], NO_HAY_MARCA)
    if vocabulario is not None and producto_desconocido(pregunta, vocabulario):
        return Respuesta([], NO_HAY_PRODUCTO)
    if filtros.bebe:
        return Respuesta([], NO_HAY_BEBE)
    aviso_calzado = ""
    if "calzado" in filtros.prendas and "botas" in filtros.prendas:
        # "¿botas o zapatillas?": las botas sí se venden; se avisa de lo otro y se muestran las botas
        filtros = replace(filtros, prendas=tuple(p for p in filtros.prendas if p != "calzado"))
        aviso_calzado = "No tenemos zapatillas ni zapatos, pero sí botas"
    if filtros.no_vendido or "calzado" in filtros.prendas:  # zapatos y zapatillas: la tienda no los vende
        return Respuesta([], NO_HAY_PRODUCTO)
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
    if filtros.estampado:
        estampados = [d for d in candidatos if re.search(ESTAMPADO, normalizar(f"{d.nombre} {d.descripcion}"))]
        if estampados:
            candidatos = estampados
        else:
            mensaje = NO_HAY_ESTAMPADO if candidatos else mensaje
    if not candidatos and filtros.precio_max:  # los hay, pero más caros
        sin_precio = [d for d in documentos if cumple(d, replace(filtros, precio_max=0.0))]
        if sin_precio:
            barato = min(d.precio_min for d in sin_precio)
            return Respuesta([], f"No hay de ese tipo hasta {formatear_precio(filtros.precio_max)}. "
                                 f"Lo más barato cuesta {formatear_precio(barato)}")
    if not candidatos and filtros.material and filtros.material not in CORTES and filtros.prendas:
        # "¿vestido de lino?": vendemos vestidos, pero ninguno de ese material. Se avisa y se muestran los que hay.
        sin_material = replace(filtros, material="")
        candidatos = [d for d in documentos if cumple(d, sin_material)]
        if candidatos:
            mensaje = (f"No tenemos {describir(filtros)}. "
                       f"Estos son los {describir(sin_material)} que sí hay")
    if not candidatos and filtros.material == "manga larga":
        # Que la ficha no lo diga no prueba que no haya: se dice así y se puede consultar.
        return Respuesta([], f"No encontré {describir(filtros)} en el catálogo")
    if not candidatos and filtros.talle and (filtros.colores or filtros.prendas):
        # "camperas rojas en talle M": las hay en rojo pero no en M. Se dice en qué talles sí.
        sin_talle = replace(filtros, talle="")
        candidatos = [d for d in documentos if cumple(d, sin_talle)]
        if candidatos:
            hay = {v["talle"] for d in candidatos for v in d.variantes}
            talles = sorted((t for t in hay if any(cumple(d, replace(sin_talle, talle=normalizar(t))) for d in candidatos)),
                            key=_orden_talle)
            if talles:
                t = " y ".join([", ".join(talles[:-1]), talles[-1]] if len(talles) > 1 else talles)
                que = "en los talles" if len(talles) > 1 else "en talle"
                mensaje = f"No tenemos {describir(sin_talle)} en talle {filtros.talle.upper()}, pero sí {que} {t}"
            else:
                candidatos = []
    if not candidatos:
        return Respuesta([], NO_HAY_PRODUCTO)
    if filtros.barato:  # los k más baratos del grupo; después se ordenan por significado
        candidatos = sorted(candidatos, key=lambda d: d.precio_min)[:k]
    elif filtros.caro:
        candidatos = sorted(candidatos, key=lambda d: -d.precio_max)[:k]
    if filtros.destacado and not mensaje:
        mensaje = NO_HAY_DESTACADOS
    mensaje = mensaje or aviso_calzado
    permitidos = {d.id for d in candidatos}
    precios = {d.id: d for d in candidatos}
    if len(filtros.prendas) > 1 and not (filtros.barato or filtros.caro):  # "buzos o camperas": de las dos
        ordenados = indice.buscar_productos(vector, len(permitidos), permitidos)
        resultados = _repartir(ordenados, precios, filtros.prendas, k)
    else:
        resultados = indice.buscar_productos(vector, k, permitidos)
    if filtros.barato:  # "lo más barato": de menor a mayor precio, no por significado
        resultados = sorted(resultados, key=lambda r: precios[r.fragmento.id_producto].precio_min)
    elif filtros.caro:
        resultados = sorted(resultados, key=lambda r: -precios[r.fragmento.id_producto].precio_max)
    return Respuesta(resultados, mensaje, len(candidatos))
