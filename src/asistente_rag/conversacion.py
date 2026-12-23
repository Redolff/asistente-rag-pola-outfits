"""Memoria de la charla: qué se estaba buscando, para entender "¿y en blanca?" o "¿en talle M?"."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from asistente_rag.filtros import Filtros, normalizar

_SEGUIMIENTO = r"^(y|e|pero|tambien|en|de|con)\b"
MAX_PALABRAS = 7  # una repregunta es corta; una pregunta nueva suele ser más larga


@dataclass
class Conversacion:
    filtros: Filtros = field(default_factory=Filtros)
    productos: list = field(default_factory=list)  # lo último que se mostró

    def completar(self, pregunta: str, nuevos: Filtros) -> tuple[Filtros, bool]:
        """Si la pregunta es una repregunta, hereda de la anterior lo que no dice.

        Devuelve los filtros a usar y si hubo herencia. Una prenda nueva corta la herencia;
        un color o talle nuevo reemplaza al anterior.
        """
        anterior = self.filtros
        pide_algo = any((nuevos.colores, nuevos.talle, nuevos.material, nuevos.precio_max, nuevos.oscuro, nuevos.claro))
        corta = len(normalizar(pregunta).split()) <= MAX_PALABRAS or bool(re.search(_SEGUIMIENTO, normalizar(pregunta)))
        if nuevos.prendas or nuevos.sin_dato or not anterior.prendas or not pide_algo or not corta:
            return nuevos, False
        return replace(
            nuevos,
            prendas=anterior.prendas,
            colores=nuevos.colores or anterior.colores,
            material=nuevos.material or anterior.material,
            talle=nuevos.talle or anterior.talle,
            precio_max=nuevos.precio_max or anterior.precio_max,
            oscuro=nuevos.oscuro or (anterior.oscuro and not nuevos.claro and not nuevos.colores),
            claro=nuevos.claro or (anterior.claro and not nuevos.oscuro and not nuevos.colores),
        ), True

    def recordar(self, filtros: Filtros, productos: list) -> None:
        if filtros.prendas:  # lo que no es de productos no pisa la búsqueda anterior
            self.filtros = filtros
            self.productos = productos
