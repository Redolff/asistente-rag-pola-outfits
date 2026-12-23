"""Convierte data/catalogo_raw.json en data/documentos.jsonl (un producto por línea).

Correr con:  uv run python scripts/03_construir_documentos.py
"""

import json
from pathlib import Path

from asistente_rag.documentos import construir_documentos

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "data" / "catalogo_raw.json"
SALIDA = RAIZ / "data" / "documentos.jsonl"


def main() -> None:
    documentos = construir_documentos(ENTRADA)
    with SALIDA.open("w", encoding="utf-8") as f:
        for d in documentos:
            f.write(json.dumps(d.a_dict(), ensure_ascii=False) + "\n")
    print(f"{len(documentos)} documentos guardados en {SALIDA}")
    print(f"Sin stock: {sum(not d.disponible for d in documentos)}")
    print("\n--- Ejemplo ---")
    print(documentos[0].texto)


if __name__ == "__main__":
    main()
