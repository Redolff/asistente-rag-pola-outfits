"""Compara las dos formas de contestar preguntas de productos: reglas contra modelo local.

Necesita Ollama prendido. Corre las mismas charlas con las dos y mide aciertos, tiempo y números inventados.
El chequeo es el mismo para las dos y tolerante a la redacción: cada texto esperado cuenta si todas sus
palabras y números aparecen en la respuesta (el modelo puede parafrasear; las reglas copian).
Correr con:  uv run python scripts/12_comparar_productos.py [archivo.json ...]
"""

import json
import re
import sys
import time
from pathlib import Path

import importlib.util

from asistente_rag.asistente import Asistente
from asistente_rag.conversacion import Conversacion
from asistente_rag.filtros import normalizar
from asistente_rag.productos_modelo import ContestadorModelo, ficha, _numeros

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVOS = ["preguntas_producto.json", "preguntas_producto_tanda2.json", "preguntas_conversacion.json"]


def _cargar_11():
    spec = importlib.util.spec_from_file_location("evaluar_charlas", RAIZ / "scripts" / "11_evaluar_charlas.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def palabras(texto: str) -> set[str]:
    return set(re.findall(r"[a-z]+|\d+", normalizar(texto)))


def fallas(turno: dict, respuesta: dict) -> list[str]:
    salida = []
    dichas = palabras(respuesta["frase"])
    for esperado in turno.get("contiene", []):
        if not palabras(esperado) <= dichas:
            salida.append(f"falta «{esperado}»")
    if turno.get("productos") is not None and {p["nombre"] for p in respuesta["productos"]} != set(turno["productos"]):
        salida.append(f"productos {sorted(p['nombre'] for p in respuesta['productos'])}")
    return salida


def correr(asistente: Asistente, charlas: list[dict], etiqueta: str) -> list[tuple[str, str, str, list[str]]]:
    resultados = []
    for charla in charlas:
        memoria = Conversacion()
        for turno in charla["turnos"]:
            inicio = time.perf_counter()
            r = asistente.responder(turno["pregunta"], memoria)
            resultados.append((turno["pregunta"], r["frase"], f"{time.perf_counter() - inicio:.1f}", fallas(turno, r)))
    return resultados


def main() -> None:
    archivos = sys.argv[1:] or ARCHIVOS
    modulo = _cargar_11()
    charlas = []
    for a in archivos:
        for c in json.loads((RAIZ / "evaluaciones" / a).read_text(encoding="utf-8")):
            charlas.append(modulo._como_charla(c) if "turnos" not in c else c)
    # solo preguntas de productos (las de la tienda y las de búsqueda no cambian con el modelo)
    asistente = Asistente()
    reglas = correr(asistente, charlas, "reglas")
    contestador = ContestadorModelo()
    asistente.contestador = contestador
    modelo = correr(asistente, charlas, "modelo")

    print(f"{'Pregunta':<62}{'reglas':<8}{'modelo':<8}")
    for (p, fr_r, t_r, f_r), (_, fr_m, t_m, f_m) in zip(reglas, modelo):
        if fr_r == fr_m and not f_r:
            continue  # misma respuesta (tienda, búsqueda): no depende del modelo
        print(f"{p[:60]:<62}{'OK' if not f_r else 'MAL':<8}{'OK' if not f_m else 'MAL':<8}")
        if f_m:
            print(f"    modelo: {fr_m[:230]!r}  {f_m}")
        elif fr_r != fr_m:
            print(f"    modelo: {fr_m[:230]!r}")
    afectadas = [(r, m) for r, m in zip(reglas, modelo) if r[1] != m[1] or r[3]]
    print(f"\nPreguntas que cambian con el modelo: {len(afectadas)}")
    print(f"  reglas: {sum(not r[3] for r, _ in afectadas)} bien | modelo: {sum(not m[3] for _, m in afectadas)} bien")
    print(f"Todas las charlas: reglas {sum(not r[3] for r in reglas)}/{len(reglas)} | modelo {sum(not m[3] for m in modelo)}/{len(modelo)}")
    t = contestador.tiempos
    print(f"Tiempo del modelo por producto: {sum(t) / len(t):.1f} s en promedio, máximo {max(t):.1f} s ({len(t)} llamadas)")
    print(f"Respuestas descartadas por números inventados: {len(contestador.descartadas)}")
    for d in contestador.descartadas:
        print("   ", d[:200])


if __name__ == "__main__":
    main()
