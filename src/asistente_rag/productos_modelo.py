"""Lo mismo que `productos.contestar`, pero redacta un modelo de lenguaje local con la ficha delante.

Es para **comparar** contra las reglas. Barandas que pone el código, no el modelo:
- el modelo solo ve la ficha del producto y debe contestar "NO_HAY_DATO" si no está;
- si la respuesta tiene un número que no aparece en la ficha ni en la pregunta, se descarta.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

import httpx

from asistente_rag.documentos import Documento
from asistente_rag.filtros import normalizar
from asistente_rag.productos import Contestacion
from asistente_rag.generacion import RedactorOllama

SENTINELA = "NO_HAY_DATO"
INSTRUCCIONES = (
    "Sos la vendedora de una tienda de ropa argentina. Respondé la pregunta de la clienta usando "
    "SOLO la ficha del producto. Reglas: (1) usá únicamente datos que estén escritos en la ficha; "
    "(2) si la ficha no tiene el dato, respondé exactamente NO_HAY_DATO y nada más; "
    "(3) para medidas, copiá el número de la tabla; (4) respondé en una o dos frases cortas, "
    "en español rioplatense, sin saludar."
)


def _numeros(texto: str) -> set[str]:
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", texto)}


def ficha(d: Documento) -> str:
    partes = [f"Producto: {d.nombre}", "Descripción:", d.descripcion]
    if d.medidas:
        partes += ["Tabla de medidas:", d.medidas]
    return "\n".join(partes)


@dataclass
class ContestadorModelo:
    redactor: RedactorOllama = field(default_factory=lambda: RedactorOllama(max_tokens=160))
    tiempos: list[float] = field(default_factory=list)
    descartadas: list[str] = field(default_factory=list)  # respuestas con números inventados

    def __call__(self, pregunta: str, productos: list[Documento]) -> list[Contestacion]:
        salida = []
        for d in productos:
            mensajes = [
                {"role": "system", "content": INSTRUCCIONES},
                {"role": "user", "content": f"{ficha(d)}\n\nPregunta de la clienta: {pregunta}"},
            ]
            inicio = time.perf_counter()
            try:
                texto = self.redactor.redactar(mensajes).strip()
            except httpx.HTTPError:
                texto = SENTINELA
            self.tiempos.append(time.perf_counter() - inicio)
            texto = re.sub(r"(?s)<think>.*?</think>", "", texto).strip()
            if SENTINELA in texto or not texto:
                salida.append(Contestacion(d, f"No tengo ese dato de {d.nombre}.", False))
            elif not _numeros(texto) <= _numeros(ficha(d)) | _numeros(pregunta):
                self.descartadas.append(f"{d.nombre}: {texto}")
                salida.append(Contestacion(d, f"No tengo ese dato de {d.nombre}.", False))
            else:
                salida.append(Contestacion(d, f"{d.nombre}: {texto}", True))
        return salida
