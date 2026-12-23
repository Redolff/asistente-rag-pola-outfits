"""Genera data/fragmentos.jsonl a partir del catálogo descargado.

Correr con:  uv run python scripts/04_fragmentar.py
"""

import json
from collections import Counter
from pathlib import Path

from transformers import AutoTokenizer

from asistente_rag.documentos import construir_documentos
from asistente_rag.fragmentos import MAX_TOKENS, fragmentar

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "data" / "catalogo_raw.json"
SALIDA = RAIZ / "data" / "fragmentos.jsonl"
MODELO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def main() -> None:
    # Se cuentan los tokens con el mismo tokenizador que usa el modelo de embeddings.
    tokenizador = AutoTokenizer.from_pretrained(MODELO)

    def contar(texto: str) -> int:
        return len(tokenizador(texto, verbose=False)["input_ids"])

    documentos = construir_documentos(ENTRADA)
    fragmentos = [f for d in documentos for f in fragmentar(d, contar)]
    with SALIDA.open("w", encoding="utf-8") as archivo:
        for f in fragmentos:
            archivo.write(json.dumps(f.a_dict(), ensure_ascii=False) + "\n")

    print(f"{len(documentos)} productos -> {len(fragmentos)} fragmentos")
    print("Por sección:", dict(Counter(f.seccion for f in fragmentos)))
    largos = [contar(f.texto) for f in fragmentos]
    print(f"Tokens máximos: {max(largos)} (límite {MAX_TOKENS})")
    print("\n--- Fragmentos de un producto con medidas ---")
    ejemplo = next(f.id_producto for f in fragmentos if f.seccion == "medidas")
    for f in fragmentos:
        if f.id_producto == ejemplo:
            print(f"\n[{f.seccion} #{f.numero}, {contar(f.texto)} tokens]\n{f.texto}")


if __name__ == "__main__":
    main()
