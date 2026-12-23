"""Preguntas sobre la tienda (no sobre productos): envíos, pagos, local, cambios.

Los datos salen de `data/tienda.json` (lo arma `scripts/10_datos_tienda.py` leyendo las páginas
públicas). El código arma las frases con esos datos: no hay modelo que pueda inventar uno.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from asistente_rag.filtros import normalizar

ENVIO = r"\b(envi(o|os|as|an|ar|amos|ado)|despach\w*|domicilio|me llega\w*|llegan?|mandan?|mandas)\b"
CUOTAS = r"\b(cuotas?|tarjetas?|credito|debito|sin interes|financi\w+)\b"
DESCUENTO = r"\b(transferencias?|descuentos?|promos?|promociones)\b"
COMPRAR = r"\b(como (hago para |se |puedo )?compr\w+|proceso de compra|pasos para comprar)\b"
PAGOS = r"\b(medios? de pago|formas? de pago|como (pago|pagar|se paga|compro)|pagos?|pagar|pagando|mercado ?pago|qr)\b"
LOCAL = r"\b(local|fisic[ao]|presencial|visitarlos|direccion|ubicacion|ubicados?|sucursal|showroom|donde (queda|esta|estan|los encuentro)|retirar|retiro)\b"
CAMBIOS = r"\b(cambi(o|os|ar|arlo)|devol\w+|arrepent\w+)\b"
CONTACTO = (r"\b(whatsapp|wsp|telefono|contacto|contactar|comunicar\w*|hablar con|hablar|duena|dueno|"
            r"persona real|atencion humana|no sea un asistente|alguien real)\b")
# Lo que la web no dice: se contesta "No tengo ese dato" (y el WhatsApp), no se inventa.
SIN_DATO = r"\b(garantia|factura|facturas|mayorista|por mayor|reservar|reserva|apartar|senar|sena|efectivo|horarios?|cuanto (tarda|demora)\w*|cuando (llega|llegan)|tarda\w* en llegar|abren|abre|cierra\w*|cuanto (sale|cuesta|tarda|demora)\w* (el )?(envio|correo)|costo (de|del) envio|(dias|plazo|demora)\b.*\benvio|envio\b.*\b(cuanto|dias|demora|tarda|gratis|cuesta|costo))\b"


@dataclass(frozen=True)
class Respuesta:
    lineas: list[str]
    sin_dato: bool = False  # parte de la pregunta no está en la web
    contacto: bool = False  # conviene mostrar el WhatsApp


def cargar(carpeta: Path) -> dict:
    try:
        return json.loads((carpeta / "tienda.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _lista(items: list[str]) -> str:
    return ", ".join(items[:-1]) + " o " + items[-1]


def responder(pregunta: str, datos: dict) -> Respuesta | None:
    """None si la pregunta no es sobre la tienda."""
    if not datos:
        return None
    t = normalizar(pregunta)
    hay = lambda patron: bool(re.search(patron, t))  # noqa: E731
    lineas: list[str] = []
    contacto = False

    transferencia = hay(r"\btransferencias?\b|\bdescuentos?\b|\bpromos?\b|\bpromociones\b")
    cuotas = hay(CUOTAS)
    if hay(CAMBIOS):
        lineas.append(
            f"Podés pedir cambios y devoluciones dentro de los {datos['dias_para_cambios']} días corridos "
            f"de la compra: en el local ({datos['direccion_local']}) o escribiendo a {datos['email']} "
            "o por WhatsApp."
        )
        contacto = True
    if hay(ENVIO):
        if datos.get("envios_todo_el_pais"):
            lineas.append("Hacemos envíos a todo el país: el pedido te llega al domicilio que cargues al comprar.")
    if cuotas:
        lineas.append(f"Pagando con tarjeta tenés {datos['cuotas_sin_interes']} cuotas sin interés.")
    if transferencia:
        lineas.append(f"Pagando con transferencia tenés {datos['descuento_transferencia']}% de descuento.")
    if hay(COMPRAR) and datos.get("pasos_compra"):
        lineas.append("Para comprar desde la página: " + " ".join(f"{i}. {p}" for i, p in enumerate(datos["pasos_compra"], 1)))
    if hay(PAGOS) and not (cuotas or transferencia):
        lineas.append(f"Podés pagar desde la página con {_lista(datos['medios_de_pago'])}.")
    if hay(LOCAL) and not hay(CAMBIOS):
        lineas.append(f"El local está en {datos['direccion_local']}.")
    if hay(CONTACTO):
        contacto = True
        lineas.append("Podés consultarnos por WhatsApp.")

    sin_dato = hay(SIN_DATO)
    if sin_dato:
        lineas.append("Ese dato (costo, plazo u horarios) no lo tengo.")
        contacto = True
    if not lineas:
        return None
    return Respuesta(lineas, sin_dato, contacto)
