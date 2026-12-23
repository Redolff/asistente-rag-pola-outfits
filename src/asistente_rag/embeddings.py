"""Convierte textos en vectores. La interfaz permite cambiar de modelo sin tocar el resto."""

from __future__ import annotations

from typing import Protocol

import numpy as np

MODELO_LOCAL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class Embedder(Protocol):
    nombre: str

    def embeber(self, textos: list[str]) -> np.ndarray:
        """Devuelve una matriz (textos x dimensiones) con filas de largo 1."""
        ...


class EmbedderLocal:
    """Modelo de sentence-transformers que corre en esta máquina."""

    def __init__(self, nombre: str = MODELO_LOCAL) -> None:
        # Se importa acá porque cargar la librería tarda y los tests no la necesitan.
        from sentence_transformers import SentenceTransformer

        self.nombre = nombre
        self._modelo = SentenceTransformer(nombre)

    def embeber(self, textos: list[str]) -> np.ndarray:
        return self._modelo.encode(textos, normalize_embeddings=True, show_progress_bar=False)
