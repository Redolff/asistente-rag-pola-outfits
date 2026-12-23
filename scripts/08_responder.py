"""Pregunta desde la terminal. No usa ningún modelo de lenguaje: la frase la arma el código.

Correr con:  uv run python scripts/08_responder.py "algún pantalón de lino?"
"""

import sys

from asistente_rag.asistente import Asistente


def main() -> None:
    if not sys.argv[1:]:
        sys.exit('Uso: uv run python scripts/08_responder.py "tu pregunta"')
    asistente = Asistente()
    for pregunta in sys.argv[1:]:
        r = asistente.responder(pregunta)
        print(f"\n>>> {pregunta}\n{r['frase']}")
        for p in r["productos"]:
            print(f"- {p['nombre']}. {' '.join(p['detalles'])}\n  {p['url']}")
        print(f"  ({r['segundos']} s)")


if __name__ == "__main__":
    main()
