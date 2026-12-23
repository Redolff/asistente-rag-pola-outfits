"""Contacto de la tienda: se lee de su página pública y se guarda en `data/` (que git ignora).

Así el número de la dueña no queda escrito en el repositorio.
"""

from __future__ import annotations

import json
import re
from pathlib import Path


def extraer_whatsapp(html: str) -> str:
    """El primer enlace `https://wa.me/<número>` de la página (sin el texto precargado)."""
    encontrado = re.search(r"wa\.me/(\d{10,15})", html)
    return f"https://wa.me/{encontrado.group(1)}" if encontrado else ""


def guardar(whatsapp: str, carpeta: Path) -> None:
    carpeta.mkdir(exist_ok=True)
    (carpeta / "contacto.json").write_text(json.dumps({"whatsapp": whatsapp}), encoding="utf-8")


def cargar(carpeta: Path) -> str:
    try:
        return json.loads((carpeta / "contacto.json").read_text(encoding="utf-8")).get("whatsapp", "")
    except FileNotFoundError:
        return ""
