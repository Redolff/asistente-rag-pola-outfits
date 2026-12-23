"""Genera los embeddings de los fragmentos y los guarda en data/indice/.

Antes: scripts 02 (descargar) y 04 (fragmentar).
Correr con:  uv run python scripts/05_indexar.py
"""

import json
from pathlib import Path

from asistente_rag.embeddings import EmbedderLocal
from asistente_rag.fragmentos import Fragmento
from asistente_rag.indice import IndiceNumpy

DATOS = Path(__file__).resolve().parent.parent / "data"


def main() -> None:
    with (DATOS / "fragmentos.jsonl").open(encoding="utf-8") as archivo:
        fragmentos = [Fragmento(**json.loads(linea)) for linea in archivo]
    embedder = EmbedderLocal()
    vectores = embedder.embeber([f.texto for f in fragmentos])
    IndiceNumpy(fragmentos, vectores, embedder.nombre).guardar(DATOS / "indice")
    print(f"{vectores.shape[0]} vectores de {vectores.shape[1]} números -> data/indice/")


if __name__ == "__main__":
    main()
