"""Genera los embeddings de los fragmentos y los guarda en data/<carpeta>/.

Antes: scripts 02 (descargar) y 04 (fragmentar).
Ejemplos:
  uv run python scripts/05_indexar.py                                  # MiniLM + NumPy -> data/indice
  uv run python scripts/05_indexar.py --modelo e5 --salida indice_e5   # e5-small + NumPy
  uv run python scripts/05_indexar.py --modelo e5 --qdrant --salida indice_e5_qdrant
Para usar otro índice en el asistente o en las evaluaciones:  ASISTENTE_INDICE=indice_e5 ...
"""

import argparse
import json
from pathlib import Path

from asistente_rag.embeddings import MODELO_E5, MODELO_LOCAL, EmbedderLocal
from asistente_rag.fragmentos import Fragmento
from asistente_rag.indice import IndiceNumpy, IndiceQdrant

DATOS = Path(__file__).resolve().parent.parent / "data"
MODELOS = {"minilm": MODELO_LOCAL, "e5": MODELO_E5}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", choices=MODELOS, default="minilm")
    ap.add_argument("--qdrant", action="store_true", help="guardar en Qdrant local en vez de NumPy")
    ap.add_argument("--salida", default="indice", help="carpeta dentro de data/")
    args = ap.parse_args()
    with (DATOS / "fragmentos.jsonl").open(encoding="utf-8") as archivo:
        fragmentos = [Fragmento(**json.loads(linea)) for linea in archivo]
    embedder = EmbedderLocal(MODELOS[args.modelo])
    vectores = embedder.embeber_documentos([f.texto for f in fragmentos])
    salida = DATOS / args.salida
    if args.qdrant:
        IndiceQdrant.crear(fragmentos, vectores, embedder.nombre, salida)
    else:
        IndiceNumpy(fragmentos, vectores, embedder.nombre).guardar(salida)
    print(f"{vectores.shape[0]} vectores de {vectores.shape[1]} números -> data/{args.salida}/ "
          f"({'Qdrant' if args.qdrant else 'NumPy'}, {embedder.nombre})")


if __name__ == "__main__":
    main()
