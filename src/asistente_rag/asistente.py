"""Une todo: busca los productos y arma la respuesta. Lo usan la terminal y la web."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from asistente_rag import contacto, tienda
from asistente_rag.conversacion import Conversacion
from asistente_rag.buscador import NO_HAY_DATO, NO_HAY_PRODUCTO, buscar
from asistente_rag.documentos import Documento
from asistente_rag.embeddings import EmbedderLocal
from asistente_rag.filtros import COLORES, Filtros, extraer, normalizar
from asistente_rag.frases import describir, frase
from asistente_rag.indice import IndiceNumpy

DATOS = Path(__file__).resolve().parents[2] / "data"


def foto(d: Documento, colores: tuple[str, ...]) -> str:
    """La foto de la variante del color pedido; si no hay, la principal."""
    for v in d.variantes:
        color = normalizar(v["color"])
        if colores and v.get("imagen") and all(re.search(COLORES[c], color) for c in colores):
            return v["imagen"]
    return d.imagen


def ficha_para_mostrar(d: Documento, colores: tuple[str, ...] = ()) -> dict:
    """Los datos salen del catálogo tal cual."""
    return {
        "nombre": d.nombre,
        "detalles": d.disponibilidad.splitlines(),  # colores, talles y precio
        "url": d.url,
        "imagen": foto(d, colores),
    }


class Asistente:
    def __init__(self, datos: Path = DATOS) -> None:
        with (datos / "documentos.jsonl").open(encoding="utf-8") as archivo:
            self.documentos = [Documento(**json.loads(linea)) for linea in archivo]
        self._por_id = {d.id: d for d in self.documentos}
        self._indice = IndiceNumpy.cargar(datos / "indice")
        self._embedder = EmbedderLocal(self._indice.modelo)
        self._whatsapp = contacto.cargar(datos)
        self._tienda = tienda.cargar(datos)

    @staticmethod
    def _sin_variante(anteriores: list[Documento], filtros: Filtros) -> str:
        """Repregunta sin resultados ("¿en talle M?"): decir qué hay de lo que se venía viendo."""
        partes = []
        for d in anteriores:
            colores = {v["color"] for v in d.variantes if not filtros.colores or all(
                re.search(COLORES[c], normalizar(v["color"])) for c in filtros.colores)}
            talles = sorted({v["talle"] for v in d.variantes if v["color"] in colores}) if colores else []
            if talles:
                partes.append(f"{d.nombre}: talles {', '.join(talles)}")
        if partes:
            return f"No tenemos {describir(filtros)}. De lo que veníamos viendo hay " + "; ".join(partes) + "."
        return f"No tenemos {describir(filtros)}."

    def responder(self, pregunta: str, charla: Conversacion | None = None) -> dict:
        inicio = time.perf_counter()
        charla = charla if charla is not None else Conversacion()
        de_la_tienda = tienda.responder(pregunta, self._tienda)
        if de_la_tienda:  # envíos, pagos, local, cambios: salen de la web de la tienda
            return {
                "frase": " ".join(de_la_tienda.lineas),
                "whatsapp": self._whatsapp if de_la_tienda.contacto else "",
                "productos": [],
                "segundos": round(time.perf_counter() - inicio, 1),
            }
        filtros, seguimiento = charla.completar(pregunta, extraer(pregunta))
        vector = self._embedder.embeber([pregunta])[0]
        hallado = buscar(pregunta, vector, self._indice, self.documentos, filtros=filtros)
        encontrados = [self._por_id[r.fragmento.id_producto] for r in hallado.resultados]
        if hallado.mensaje:  # "no tenemos", "no hay en oferta"...
            texto = hallado.mensaje + (":" if encontrados else ".")
        else:
            texto = frase(filtros, len(encontrados), hallado.total)
        if seguimiento and hallado.mensaje == NO_HAY_PRODUCTO and charla.productos:
            texto = self._sin_variante(charla.productos, filtros)
        charla.recordar(filtros, encontrados)
        con_contacto = hallado.mensaje == NO_HAY_DATO and self._whatsapp
        if con_contacto:  # lo que el catálogo no sabe, lo puede coordinar la dueña
            texto += " Para consultarlo, escribile a la dueña por WhatsApp."
        return {
            "frase": texto,
            "whatsapp": self._whatsapp if con_contacto else "",
            "productos": [ficha_para_mostrar(d, filtros.colores) for d in encontrados],
            "segundos": round(time.perf_counter() - inicio, 1),
        }
