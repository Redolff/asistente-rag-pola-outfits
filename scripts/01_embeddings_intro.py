"""Primer contacto con embeddings: ¿qué tan cerca quedan tres frases?

Correr con:  uv run python scripts/01_embeddings_intro.py
"""

from sentence_transformers import SentenceTransformer, util

MODELO = "paraphrase-multilingual-MiniLM-L12-v2"

FRASES = [
    "Vestido largo de lino para verano",
    "Vestido fresco de fibra natural",
    "Cartera de cuero con cierre dorado",
]


def main() -> None:
    modelo = SentenceTransformer(MODELO)
    vectores = modelo.encode(FRASES)
    print(f"Cada frase es un vector de {vectores.shape[1]} números.\n")

    # Similitud coseno: 1 = mismo significado, 0 = sin relación.
    for i in range(len(FRASES)):
        for j in range(i + 1, len(FRASES)):
            similitud = util.cos_sim(vectores[i], vectores[j]).item()
            print(f"{similitud:.2f}  |  {FRASES[i]}  <->  {FRASES[j]}")


if __name__ == "__main__":
    main()
