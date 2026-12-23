"""Descarga el catálogo público de Pola Outfits (Storefront API de Tienda Nube).

Guarda la respuesta cruda en data/catalogo_raw.json (la carpeta data/ no se sube a git).
No necesita token: la Storefront API solo expone lo que ve cualquier compradora.

Correr con:  uv run python scripts/02_descargar_catalogo.py
"""

import json
import time
from pathlib import Path

import httpx

from asistente_rag.contacto import extraer_whatsapp, guardar

URL = "https://polaoutfits.com.ar/api/2026-11/products"
CAMPOS = (
    "id,name,description,handle,variants,images,categories,brand,"
    "tags,attributes,seo_title,seo_description,created_at,updated_at"
)
POR_PAGINA = 50
SALIDA = Path(__file__).resolve().parent.parent / "data" / "catalogo_raw.json"
CLIENTE = {"Storefront-Client": "asistente-rag/0.1.0"}


def pedir_pagina(cliente: httpx.Client, pagina: int) -> dict:
    """Pide una página; si la API dice 'bajá el ritmo' (429), espera y reintenta."""
    for _ in range(5):
        r = cliente.get(URL, params={"page": pagina, "per_page": POR_PAGINA, "fields": CAMPOS})
        if r.status_code == 429:
            time.sleep(int(r.headers.get("Retry-After", "5")))
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError("La API siguió respondiendo 429 tras 5 intentos")


def main() -> None:
    productos: list[dict] = []
    with httpx.Client(headers=CLIENTE, timeout=30) as cliente:
        pagina = 1
        while True:
            datos = pedir_pagina(cliente, pagina)
            productos += datos["data"]
            total_paginas = datos["pagination"]["total_pages"]
            print(f"Página {pagina}/{total_paginas}: {len(productos)} productos")
            if pagina >= total_paginas:
                break
            pagina += 1

    portada = httpx.get("https://polaoutfits.com.ar/", headers=CLIENTE, timeout=30, follow_redirects=True)
    whatsapp = extraer_whatsapp(portada.text)
    guardar(whatsapp, SALIDA.parent)
    print("WhatsApp de la tienda:", "guardado en data/contacto.json" if whatsapp else "no encontrado")

    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(json.dumps(productos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Guardado en {SALIDA} ({SALIDA.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
