"""Busca productos por significado (todavía sin modelo de lenguaje que redacte).

Correr con:  uv run python scripts/06_buscar.py "algo fresco para el verano"
"""

import os
import json
import sys
from pathlib import Path

from asistente_rag.buscador import buscar
from asistente_rag.documentos import Documento
from asistente_rag.embeddings import EmbedderLocal
from asistente_rag.indice import cargar_indice

DATOS = Path(__file__).resolve().parent.parent / "data"


def main() -> None:
    preguntas = sys.argv[1:]
    if not preguntas:
        sys.exit('Uso: uv run python scripts/06_buscar.py "tu pregunta"')
    indice = cargar_indice(DATOS / os.environ.get("ASISTENTE_INDICE", "indice"))
    embedder = EmbedderLocal(indice.modelo)  # el mismo modelo con el que se indexó
    with (DATOS / "documentos.jsonl").open(encoding="utf-8") as archivo:
        documentos = [Documento(**json.loads(linea)) for linea in archivo]
    productos = {d.id: d for d in documentos}

    for pregunta, vector in zip(preguntas, embedder.embeber(preguntas)):
        print(f"\n>>> {pregunta}")
        respuesta = buscar(pregunta, vector, indice, documentos)
        if respuesta.mensaje:
            print(f"  {respuesta.mensaje}")
        for r in respuesta.resultados:
            p = productos[r.fragmento.id_producto]
            print(f"  {r.similitud:.2f}  {p.nombre} ({p.categoria})  {p.url}")


if __name__ == "__main__":
    main()
