"""Corre charlas completas (varias preguntas seguidas) contra el asistente, con memoria.

Cada turno puede pedir: `contiene` (textos que debe tener la frase), `no_contiene`, y `productos`
(los nombres que debe mostrar, exactos y en cualquier orden). Una pregunta suelta es una charla de un turno.
Correr con:  uv run python scripts/11_evaluar_charlas.py [evaluaciones/preguntas_conversacion.json]
"""

import json
import sys
from pathlib import Path

from asistente_rag.asistente import Asistente
from asistente_rag.conversacion import Conversacion

RAIZ = Path(__file__).resolve().parent.parent


def revisar(turno: dict, respuesta: dict) -> list[str]:
    fallas = []
    frase = respuesta["frase"].lower()
    for texto in turno.get("contiene", []):
        if texto.lower() not in frase:
            fallas.append(f"falta «{texto}»")
    for texto in turno.get("no_contiene", []):
        if texto.lower() in frase:
            fallas.append(f"sobra «{texto}»")
    if "productos" in turno and turno["productos"] is not None:
        mostrados = {p["nombre"] for p in respuesta["productos"]}
        if mostrados != set(turno["productos"]):
            fallas.append(f"productos {sorted(mostrados)} en vez de {sorted(turno['productos'])}")
    return fallas


def _como_charla(caso: dict) -> dict:
    """Los casos de `preguntas_producto.json` (datos_clave / respuesta) son charlas de un turno."""
    turno = {"pregunta": caso["pregunta"], "contiene": caso.get("datos_clave", [])}
    if caso.get("respuesta"):
        turno["contiene"] = [caso["respuesta"]]
    if caso["tipo"] in ("sin_dato", "sin_producto"):
        turno["productos"] = [caso["producto"]] if caso["producto"] and caso["tipo"] == "sin_dato" else []
    return {"nombre": f"[{caso['tipo']}] {caso['pregunta']}", "turnos": [turno]}


def main() -> None:
    archivo = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "evaluaciones" / "preguntas_conversacion.json"
    charlas = [_como_charla(c) if "turnos" not in c else c for c in json.loads(archivo.read_text(encoding="utf-8"))]
    asistente = Asistente()
    bien = total = 0
    for charla in charlas:
        memoria = Conversacion()
        print(f"\n# {charla['nombre']}")
        for turno in charla["turnos"]:
            r = asistente.responder(turno["pregunta"], memoria)
            fallas = revisar(turno, r)
            total += 1
            bien += not fallas
            print(f"{'OK ' if not fallas else 'MAL'} {turno['pregunta']}")
            print(f"      -> {r['frase']}  {[p['nombre'] for p in r['productos']]}")
            for f in fallas:
                print(f"      ! {f}")
    print(f"\nTurnos correctos: {bien}/{total}")


if __name__ == "__main__":
    main()
