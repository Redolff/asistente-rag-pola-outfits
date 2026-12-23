"""Arma `data/tienda.json` con lo que dicen las páginas públicas de la tienda.

Envíos, cuotas, descuento por transferencia, medios de pago, local y cambios.
Cada dato se busca en el texto de la página; si no aparece, el script falla en vez de inventarlo
(así, si la tienda cambia una política, nos enteramos). El resultado queda en `data/`, que git ignora.

Correr con:  uv run python scripts/10_datos_tienda.py
"""

import html
import json
import re
import sys
from pathlib import Path

import httpx

BASE = "https://polaoutfits.com.ar"
SALIDA = Path(__file__).resolve().parent.parent / "data" / "tienda.json"
CLIENTE = {"User-Agent": "asistente-rag/0.1 (proyecto personal, solo lectura)"}


def texto_de(ruta: str) -> str:
    pagina = httpx.get(f"{BASE}/{ruta}", headers=CLIENTE, timeout=30, follow_redirects=True).text
    pagina = re.sub(r"(?is)<(script|style|svg)\b.*?</\1>", " ", pagina)
    pagina = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", pagina)
    return html.unescape(re.sub(r"<[^>]+>", " ", pagina))


def buscar(patron: str, texto: str, que: str, grupo: int = 1) -> str:
    encontrado = re.search(patron, texto, re.I)
    if not encontrado:
        sys.exit(f"No encontré «{que}» en la página: la tienda cambió o el patrón no sirve.")
    return " ".join(encontrado.group(grupo).split())


def main() -> None:
    portada = texto_de("")
    pagos = texto_de("medios-de-pago/")
    cambios = texto_de("politica-de-devolucion/")
    envios = texto_de("envios-a-domicilio/")

    medios = [m for m in ("Mercado Pago", "Tarjetas de crédito y débito", "Transferencias bancarias", "código QR")
              if m.lower() in pagos.lower()]
    if len(medios) < 4:
        sys.exit(f"Faltan medios de pago en la página: encontré {medios}")
    if not re.search(r"env[ií]os? a todo el pa[ií]s", portada, re.I):
        sys.exit("La portada ya no dice que se envía a todo el país.")
    if not re.search(r"env[ií]os? a domicilio", envios, re.I):
        sys.exit("La página de envíos cambió.")

    tramo = re.search(r"proceso de compra\??(.*?)Una vez acreditado", pagos, re.I | re.S)
    pasos = [" ".join(p.split()).rstrip(".") + "." for p in (tramo.group(1).split("\n") if tramo else []) if len(p.split()) > 2]
    if len(pasos) < 4:
        sys.exit("No encontré los pasos de compra en la página de medios de pago.")
    datos = {
        "pasos_compra": pasos,
        "envios_todo_el_pais": True,
        "cuotas_sin_interes": int(buscar(r"(\d+)\s*cuotas sin inter[eé]s", portada, "cuotas")),
        "descuento_transferencia": int(buscar(r"(\d+)\s*% de descuento con transferencia", portada, "descuento")),
        "medios_de_pago": medios,
        "direccion_local": buscar(r"Te esperamos en\s+(.+?)\.\s", cambios, "dirección del local"),
        "dias_para_cambios": int(buscar(r"(\d+)\s*d[ií]as corridos", cambios, "plazo de cambios")),
        "email": buscar(r"([\w.+-]+@polaoutfits\.com\w*)", cambios, "mail de la tienda"),
        "paginas": {
            "envios": f"{BASE}/envios-a-domicilio/",
            "pagos": f"{BASE}/medios-de-pago/",
            "cambios": f"{BASE}/politica-de-devolucion/",
            "consultas": f"{BASE}/tus-consultas-son-bienvenidas/",
        },
    }
    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Guardado en data/tienda.json:")
    for clave, valor in datos.items():
        if clave != "paginas":
            print(f"  {clave}: {valor}")


if __name__ == "__main__":
    main()
