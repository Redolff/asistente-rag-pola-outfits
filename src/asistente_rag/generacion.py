"""El modelo de lenguaje local escribe **solo una frase de presentación**.

**Hoy no se usa**: la frase la arma `frases.py` (decisión del 21/12/2026). Se conserva
para una etapa en la que el modelo tenga una tarea donde sí aporte.

Nombres, precios, colores, talles, avisos y enlaces los escribe el código: se probó
dejárselos al modelo y copiaba las fichas, se cortaba y llegó a inventar un precio.
"""

from __future__ import annotations

import re
from typing import Protocol

import httpx

from asistente_rag.documentos import Documento

MODELO_OLLAMA = "qwen3:1.7b"
URL_OLLAMA = "http://127.0.0.1:11434"  # solo esta máquina
HILOS = 3  # de 8: deja margen para seguir trabajando
FRASE_FIJA = "Esto es lo que encontré:"

INSTRUCCIONES = (
    "Sos la vendedora de una tienda de ropa argentina. Escribí UNA sola frase corta y "
    "amable (máximo 20 palabras) para presentar los productos que se muestran debajo. "
    "No nombres precios, talles, colores, materiales ni ofertas. No hagas preguntas."
)
# Si la frase toca algo que le corresponde al código, se descarta.
_PROHIBIDO = re.compile(r"\d|\$|oferta|descuento|rebaja|gratis|env[ií]o|cuota|\?", re.IGNORECASE)


class Redactor(Protocol):
    def redactar(self, mensajes: list[dict]) -> str: ...


def armar_mensajes(pregunta: str, documentos: list[Documento]) -> list[dict]:
    nombres = ", ".join(d.nombre for d in documentos)
    return [
        {"role": "system", "content": INSTRUCCIONES},
        {"role": "user", "content": f"La clienta preguntó: {pregunta}\nProductos: {nombres}"},
    ]


def presentacion(redactor: Redactor | None, pregunta: str, documentos: list[Documento]) -> str:
    """La frase del modelo, o una fija si el modelo no está o se pasa de lo permitido."""
    if redactor is None:
        return FRASE_FIJA
    try:
        frase = redactor.redactar(armar_mensajes(pregunta, documentos))
    except httpx.HTTPError:  # Ollama apagado o colgado: el asistente sigue andando
        return FRASE_FIJA
    frase = frase.strip().strip('"').split("\n")[0]
    if not frase or len(frase.split()) > 30 or _PROHIBIDO.search(frase):
        return FRASE_FIJA
    return frase


class RedactorOllama:
    """Modelo servido por Ollama en esta máquina (hay que tener `ollama serve` corriendo)."""

    def __init__(self, modelo: str = MODELO_OLLAMA, hilos: int = HILOS, max_tokens: int = 60) -> None:
        self.modelo, self.hilos, self.max_tokens = modelo, hilos, max_tokens

    def redactar(self, mensajes: list[dict], esquema: dict | None = None) -> str:
        respuesta = httpx.post(
            f"{URL_OLLAMA}/api/chat",
            json={
                "model": self.modelo,
                "messages": mensajes,
                "stream": False,
                **({"format": esquema} if esquema else {}),  # salida en JSON con esa forma
                "think": False,  # sin razonamiento largo: en CPU tarda demasiado
                "keep_alive": "2m",  # después libera la memoria
                "options": {"temperature": 0, "num_predict": self.max_tokens, "num_thread": self.hilos},
            },
            timeout=120,
        )
        respuesta.raise_for_status()
        return respuesta.json()["message"]["content"]
