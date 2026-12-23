"""Une todo: busca los productos y arma la respuesta. Lo usan la terminal y la web."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from asistente_rag import contacto
from asistente_rag.buscador import NO_HAY_DATO, buscar
from asistente_rag.documentos import Documento
from asistente_rag.embeddings import EmbedderLocal
from asistente_rag.filtros import COLORES, extraer, normalizar
from asistente_rag.frases import frase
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

    def responder(self, pregunta: str) -> dict:
        inicio = time.perf_counter()
        vector = self._embedder.embeber([pregunta])[0]
        hallado = buscar(pregunta, vector, self._indice, self.documentos)
        filtros = extraer(pregunta)
        encontrados = [self._por_id[r.fragmento.id_producto] for r in hallado.resultados]
        if hallado.mensaje:  # "no tenemos", "no hay en oferta"...
            texto = hallado.mensaje + (":" if encontrados else ".")
        else:
            texto = frase(filtros, len(encontrados), hallado.total)
        con_contacto = hallado.mensaje == NO_HAY_DATO and self._whatsapp
        if con_contacto:  # lo que el catálogo no sabe, lo puede coordinar la dueña
            texto += " Para consultarlo, escribile a la dueña por WhatsApp."
        return {
            "frase": texto,
            "whatsapp": self._whatsapp if con_contacto else "",
            "productos": [ficha_para_mostrar(d, filtros.colores) for d in encontrados],
            "segundos": round(time.perf_counter() - inicio, 1),
        }
