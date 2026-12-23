"""Guarda los vectores y busca los más parecidos (versión NumPy, comparando contra todos).

Más adelante se puede reemplazar por pgvector o Qdrant manteniendo los mismos métodos.
"""

from __future__ import annotations

import json
import os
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


class IndiceQdrant:
    """Mismos métodos que IndiceNumpy, pero guardado en Qdrant (modo local: una carpeta, sin servidor).

    Qdrant hace la búsqueda con filtro por producto y agrupa por producto dentro de la base. Si algún día
    se usa un servidor Qdrant (o pgvector), solo cambia cómo se crea el cliente.
    """

    COLECCION = "fragmentos"

    def __init__(self, cliente, fragmentos: list[Fragmento], modelo: str) -> None:
        self._cliente = cliente
        self.fragmentos = fragmentos
        self.modelo = modelo

    @classmethod
    def crear(cls, fragmentos: list[Fragmento], vectores: np.ndarray, modelo: str, carpeta: Path) -> IndiceQdrant:
        from qdrant_client import QdrantClient, models

        carpeta.mkdir(parents=True, exist_ok=True)
        cliente = QdrantClient(path=str(carpeta / "qdrant"))
        if cliente.collection_exists(cls.COLECCION):
            cliente.delete_collection(cls.COLECCION)
        cliente.create_collection(
            cls.COLECCION, vectors_config=models.VectorParams(size=vectores.shape[1], distance=models.Distance.COSINE)
        )
        cliente.upsert(cls.COLECCION, points=[
            models.PointStruct(id=i, vector=vectores[i].tolist(), payload=f.a_dict()) for i, f in enumerate(fragmentos)
        ])
        (carpeta / "meta.json").write_text(json.dumps({"modelo": modelo}), encoding="utf-8")
        return cls(cliente, fragmentos, modelo)

    @classmethod
    def cargar(cls, carpeta: Path) -> IndiceQdrant:
        from qdrant_client import QdrantClient

        modelo = json.loads((carpeta / "meta.json").read_text(encoding="utf-8"))["modelo"]
        cliente = QdrantClient(path=str(carpeta / "qdrant"))
        puntos, _ = cliente.scroll(cls.COLECCION, limit=100_000, with_payload=True)
        fragmentos = [Fragmento(**p.payload) for p in sorted(puntos, key=lambda p: p.id)]
        return cls(cliente, fragmentos, modelo)

    def buscar_productos(
        self, consulta: np.ndarray, k: int = 5, permitidos: set[int] | None = None
    ) -> list[Resultado]:
        from qdrant_client import models

        filtro = None
        if permitidos is not None:
            filtro = models.Filter(must=[models.FieldCondition(key="id_producto", match=models.MatchAny(any=sorted(permitidos)))])
        grupos = self._cliente.query_points_groups(
            self.COLECCION, query=consulta.tolist(), group_by="id_producto", limit=k, group_size=1, query_filter=filtro
        ).groups
        return [Resultado(Fragmento(**g.hits[0].payload), float(g.hits[0].score)) for g in grupos]


# Índice por defecto (decidido el 24/12/2026): e5-small + Qdrant local. Se cambia con ASISTENTE_INDICE=<carpeta de data/>.
INDICE_POR_DEFECTO = "indice_e5_qdrant"


def carpeta_indice(datos: Path) -> Path:
    return datos / os.environ.get("ASISTENTE_INDICE", INDICE_POR_DEFECTO)


def cargar_indice(carpeta: Path):
    """Abre el índice que haya en la carpeta: NumPy (vectores.npy) o Qdrant (qdrant/)."""
    return IndiceQdrant.cargar(carpeta) if (carpeta / "qdrant").exists() else IndiceNumpy.cargar(carpeta)
