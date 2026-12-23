"""Corre las preguntas de evaluación contra la búsqueda actual.

Antes: scripts 02 a 05. Correr con:  uv run python scripts/07_evaluar.py [archivo_de_preguntas.json] [--modelo]
Con --modelo interpreta la pregunta el modelo local (necesita `ollama serve`).
"""

import os
import json
import sys
import time
from pathlib import Path

from asistente_rag.buscador import buscar
from asistente_rag.comprension import extraer_con_modelo
from asistente_rag.documentos import Documento
from asistente_rag.embeddings import EmbedderLocal
from asistente_rag.filtros import Filtros, extraer
from asistente_rag.evaluacion import calificar, precision, resumir
from asistente_rag.indice import cargar_indice

RAIZ = Path(__file__).resolve().parent.parent
K = 4


def main() -> None:
    argumentos = [a for a in sys.argv[1:] if not a.startswith("--")]
    entender = extraer_con_modelo if "--modelo" in sys.argv else extraer
    if "--solo-semantica" in sys.argv:  # sin filtros ni reglas: mide solo el modelo de embeddings
        entender = lambda pregunta: Filtros()
    archivo_casos = Path(argumentos[0]) if argumentos else RAIZ / "evaluaciones" / "preguntas.json"
    casos = json.loads(archivo_casos.read_text(encoding="utf-8"))
    with (RAIZ / "data" / "documentos.jsonl").open(encoding="utf-8") as archivo:
        documentos = [Documento(**json.loads(linea)) for linea in archivo]
    nombres = {d.id: d.nombre for d in documentos}

    # Si el catálogo cambió, un producto esperado puede no existir más: avisar, no medir mal.
    faltan = sorted({n for c in casos for n in c["esperados"]} - set(nombres.values()))
    if faltan:
        sys.exit(f"Productos esperados que ya no están en el catálogo: {faltan}")

    indice = cargar_indice(RAIZ / "data" / os.environ.get("ASISTENTE_INDICE", "indice"))
    vectores = EmbedderLocal(indice.modelo).embeber([c["pregunta"] for c in casos])
    notas, tiempos = [], []
    for caso, vector in zip(casos, vectores):
        inicio = time.perf_counter()
        filtros = entender(caso["pregunta"])
        tiempos.append(time.perf_counter() - inicio)
        r = buscar(caso["pregunta"], vector, indice, documentos, K, filtros)
        devueltos = [nombres[x.fragmento.id_producto] for x in r.resultados]
        notas.append(calificar(caso, devueltos, r.mensaje))

    for n in notas:
        print(f"{'OK ' if n.bien else 'MAL'} [{n.tipo}] {n.pregunta}")
        if not n.bien:
            print(f"      devolvió: {', '.join(n.devueltos)}")

    print("\nPor tipo:")
    for tipo, (bien, total) in resumir(notas).items():
        print(f"  {tipo:<13} {bien}/{total}")
    con = [n for n, c in zip(notas, casos) if c["esperados"]]
    sin = [n for n, c in zip(notas, casos) if not c["esperados"]]
    print(f"\nAcierto entre los {K} primeros: {sum(n.bien for n in con)}/{len(con)}")
    correctos, devueltos = precision(notas, casos)
    print(f"Precisión: {correctos}/{devueltos} ({correctos / devueltos:.0%})")
    print(f"Sabe decir que no: {sum(n.bien for n in sin)}/{len(sin)}")
    print(f"Entender la pregunta: {sum(tiempos) / len(tiempos):.1f} s en promedio")
    print(f"Sin revisar por Fede: {sum(not c['revisada'] for c in casos)} de {len(casos)} casos")


if __name__ == "__main__":
    main()
