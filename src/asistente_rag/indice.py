"""Guarda los vectores y busca los más parecidos (versión NumPy, comparando contra todos).

Más adelante se puede reemplazar por pgvector o Qdrant manteniendo los mismos métodos.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from asistente_rag.fragmentos import Fragmento


@dataclass(frozen=True)
class Resultado:
    fragmento: Fragmento
    similitud: float  # coseno: cuanto más cerca de 1, más parecido


class IndiceNumpy:
    def __init__(self, fragmentos: list[Fragmento], vectores: np.ndarray, modelo: str) -> None:
        if len(fragmentos) != len(vectores):
            raise ValueError("Tiene que haber un vector por fragmento")
        self.fragmentos = fragmentos
        self.vectores = vectores
        self.modelo = modelo  # vectores de modelos distintos no se pueden comparar

    def buscar_productos(
        self, consulta: np.ndarray, k: int = 5, permitidos: set[int] | None = None
    ) -> list[Resultado]:
        """Los k productos más parecidos, cada uno con su mejor fragmento.

        `permitidos` limita la búsqueda a esos ids (lo que dejaron pasar los filtros).
        """
        # Con filas de largo 1, el producto punto ES la similitud coseno.
        similitudes = self.vectores @ consulta
        resultados: list[Resultado] = []
        vistos: set[int] = set()
        for i in np.argsort(-similitudes):
            fragmento = self.fragmentos[i]
            if permitidos is not None and fragmento.id_producto not in permitidos:
                continue
            if fragmento.id_producto in vistos:
                continue
            vistos.add(fragmento.id_producto)
            resultados.append(Resultado(fragmento, float(similitudes[i])))
            if len(resultados) == k:
                break
        return resultados

    def guardar(self, carpeta: Path) -> None:
        carpeta.mkdir(parents=True, exist_ok=True)
        np.save(carpeta / "vectores.npy", self.vectores)
        datos = {"modelo": self.modelo, "fragmentos": [f.a_dict() for f in self.fragmentos]}
        (carpeta / "fragmentos.json").write_text(
            json.dumps(datos, ensure_ascii=False), encoding="utf-8"
        )

    @classmethod
    def cargar(cls, carpeta: Path) -> IndiceNumpy:
        datos = json.loads((carpeta / "fragmentos.json").read_text(encoding="utf-8"))
        fragmentos = [Fragmento(**f) for f in datos["fragmentos"]]
        return cls(fragmentos, np.load(carpeta / "vectores.npy"), datos["modelo"])
