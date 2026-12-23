"""Mide la búsqueda contra preguntas con respuesta conocida (evaluaciones/preguntas.json).

Métrica, **acierto entre los primeros k**: un caso con productos esperados está bien
si al menos uno aparece entre los k devueltos. Los casos sin productos esperados
están bien solo si no se devuelve nada. Si el caso define una `respuesta`
("No tengo ese dato"...), además el mensaje tiene que empezar así.

Segunda métrica, **precisión**: de todo lo devuelto en los casos con productos
esperados, cuántos son correctos. El acierto solo no muestra lo que se cuela.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Nota:
    pregunta: str
    tipo: str
    bien: bool
    devueltos: list[str]
    correctos: int = 0  # cuántos de los devueltos están entre los esperados


def calificar(caso: dict, devueltos: list[str], mensaje: str = "") -> Nota:
    esperados = set(caso["esperados"])
    bien = bool(esperados & set(devueltos)) if esperados else not devueltos
    bien = bien and mensaje.startswith(caso.get("respuesta", ""))
    correctos = sum(d in esperados for d in devueltos)
    return Nota(caso["pregunta"], caso["tipo"], bien, devueltos, correctos)


def precision(notas: list[Nota], casos: list[dict]) -> tuple[int, int]:
    """(correctos, devueltos) sumando los casos que tienen productos esperados."""
    con = [n for n, c in zip(notas, casos) if c["esperados"]]
    return sum(n.correctos for n in con), sum(len(n.devueltos) for n in con)


def resumir(notas: list[Nota]) -> dict[str, tuple[int, int]]:
    """{tipo: (bien, total)}."""
    resumen: dict[str, tuple[int, int]] = {}
    for nota in notas:
        bien, total = resumen.get(nota.tipo, (0, 0))
        resumen[nota.tipo] = (bien + nota.bien, total + 1)
    return resumen
