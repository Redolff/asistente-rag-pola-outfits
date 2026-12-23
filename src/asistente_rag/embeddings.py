"""Convierte textos en vectores. La interfaz permite cambiar de modelo sin tocar el resto."""

from __future__ import annotations

from typing import Protocol

import numpy as np

MODELO_LOCAL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# Revisión fijada (hash verificado el 24/12/2026): así el modelo no cambia sin que lo sepamos.
MODELO_E5 = "intfloat/multilingual-e5-small"
REVISIONES = {MODELO_E5: "614241f622f53c4eeff9890bdc4f31cfecc418b3"}


class Embedder(Protocol):
    nombre: str

    def embeber(self, textos: list[str]) -> np.ndarray:
        """Preguntas: devuelve una matriz (textos x dimensiones) con filas de largo 1."""
        ...

    def embeber_documentos(self, textos: list[str]) -> np.ndarray:
        """Textos del catálogo (lo que se guarda en el índice)."""
        ...


class EmbedderLocal:
    """Modelo de sentence-transformers que corre en esta máquina.

    Los modelos E5 se entrenaron con prefijos: "query: " para la pregunta y "passage: " para el texto
    que se busca. Sin ellos rinden peor, así que se agregan solos. MiniLM no los necesita.
    """

    def __init__(self, nombre: str = MODELO_LOCAL) -> None:
        # Se importa acá porque cargar la librería tarda y los tests no la necesitan.
        from sentence_transformers import SentenceTransformer

        self.nombre = nombre
        es_e5 = "e5" in nombre.lower()
        self._prefijo_pregunta = "query: " if es_e5 else ""
        self._prefijo_documento = "passage: " if es_e5 else ""
        self._modelo = SentenceTransformer(nombre, revision=REVISIONES.get(nombre))

    def _codificar(self, textos: list[str], prefijo: str) -> np.ndarray:
        return self._modelo.encode([prefijo + t for t in textos], normalize_embeddings=True, show_progress_bar=False)

    def embeber(self, textos: list[str]) -> np.ndarray:
        return self._codificar(textos, self._prefijo_pregunta)

    def embeber_documentos(self, textos: list[str]) -> np.ndarray:
        return self._codificar(textos, self._prefijo_documento)
