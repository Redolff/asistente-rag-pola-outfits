"""Del JSON crudo de la Storefront API a documentos de texto listos para indexar.

Un *documento* es la unidad que el RAG puede citar: un producto del catálogo.
Tiene dos partes:
  - `texto`: lo que se va a convertir en embeddings y se le muestra al modelo.
  - los metadatos (id, url, imagen, precio, categoría): sirven para citar la fuente
    y mostrarla, pero no se embeben.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path

URL_TIENDA = "https://polaoutfits.com.ar"
_BLOQUES = {"p", "div", "ul", "ol", "br", "h1", "h2", "h3", "h4", "h5", "h6"}
_IGNORAR = {"script", "style"}


class _ExtractorTexto(HTMLParser):
    """Saca las etiquetas HTML conservando los saltos de línea y las listas."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)  # convierte &oacute; -> ó
        self.partes: list[str] = []
        self._ignorando = 0
        self._primera_celda = True

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in _IGNORAR:
            self._ignorando += 1
        elif tag == "li":
            self.partes.append("\n- ")
        elif tag == "tr":
            self.partes.append("\n")
            self._primera_celda = True
        elif tag in ("td", "th"):
            if not self._primera_celda:
                self.partes.append(" | ")
            self._primera_celda = False
        elif tag in _BLOQUES:
            self.partes.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _IGNORAR:
            self._ignorando -= 1
        elif tag in _BLOQUES or tag in ("li", "tr"):
            self.partes.append("\n")

    def handle_data(self, data: str) -> None:
        # Los saltos de línea que el HTML trae entre etiquetas no son texto del producto.
        if self._ignorando or (not data.strip() and "\n" in data):
            return
        self.partes.append(data)


def limpiar_html(crudo: str) -> str:
    """HTML -> texto plano, con una idea por línea y sin espacios de sobra."""
    extractor = _ExtractorTexto()
    extractor.feed(crudo or "")
    texto = html.unescape("".join(extractor.partes)).replace("\xa0", " ")
    lineas = (re.sub(r"[ \t]+", " ", linea).strip() for linea in texto.splitlines())
    return "\n".join(linea for linea in lineas if linea and linea != "-")


def _proporcion_mayusculas(texto: str) -> float:
    letras = [c for c in texto if c.isalpha()]
    return sum(c.isupper() for c in letras) / len(letras) if letras else 0.0


def _a_oracion(linea: str) -> str:
    """'HOLA. COMO ESTAS' -> 'Hola. Como estas' (minúsculas + mayúscula tras cada punto)."""
    minuscula = linea.lower()
    return re.sub(
        r"(^|[.!?]\s+|^-\s*|^[¿¡])([a-záéíóúñü])",
        lambda m: m.group(1) + m.group(2).upper(),
        minuscula,
    )


def normalizar_mayusculas(texto: str, umbral: float = 0.7) -> str:
    """Pasa a minúsculas las líneas escritas casi todas en MAYÚSCULAS.

    Las descripciones de Pola vienen a veces en mayúsculas sostenidas, que un modelo
    de embeddings lee distinto que el texto normal. Las líneas con mayúsculas y
    minúsculas mezcladas (texto bien escrito) no se tocan.
    """
    return "\n".join(_normalizar_linea(linea, umbral) for linea in texto.splitlines())


def _normalizar_linea(linea: str, umbral: float) -> str:
    if " | " in linea:  # fila de tabla: solo se arregla la etiqueta; talles y números quedan
        if linea.startswith("|"):  # primera celda vacía: son todos talles
            return linea
        etiqueta, resto = linea.split(" | ", 1)
        return f"{_normalizar_linea(etiqueta, umbral)} | {resto}"
    return _a_oracion(linea) if _proporcion_mayusculas(linea) > umbral else linea


def formatear_precio(valor: float) -> str:
    """94900 -> '$94.900' (formato argentino)."""
    return "$" + f"{valor:,.0f}".replace(",", ".")


@dataclass(frozen=True)
class Documento:
    id: int
    nombre: str
    categoria: str
    url: str
    imagen: str
    precio_min: float
    precio_max: float
    disponible: bool
    texto: str
    # Las mismas líneas de `texto`, separadas por sección para fragmentar.
    descripcion: str
    medidas: str
    disponibilidad: str
    # Combinaciones reales en stock, para filtrar: {color, talle, precio, oferta}.
    variantes: list[dict] = field(default_factory=list)

    def a_dict(self) -> dict:
        return asdict(self)


def _titulo(nombre: str) -> str:
    return nombre.title() if nombre.isupper() else nombre


def _variantes_disponibles(producto: dict) -> list[dict]:
    """Variantes visibles y con stock (o sin control de stock)."""
    return [
        v
        for v in producto["variants"]
        if v.get("visible", True) and (not v.get("stock_management") or (v.get("stock") or 0) > 0)
    ]


def _opciones(producto: dict, variantes: list[dict]) -> dict[str, list[str]]:
    """{'Color': ['AZUL'], 'Talle': ['S', 'M']} sin repetir y respetando el orden."""
    atributos = producto.get("attributes") or []
    opciones: dict[str, list[str]] = {}
    for v in variantes:
        valores = v.get("values") or []
        # Cada valor corresponde al atributo de la misma posición (Color, Talle...).
        # Si no coinciden las cantidades, se agrupan bajo "Opciones" para no inventar.
        nombres = atributos if len(atributos) == len(valores) else ["Opciones"] * len(valores)
        for nombre, valor in zip(nombres, valores):
            lista = opciones.setdefault(nombre, [])
            if valor not in lista:
                lista.append(valor)
    return opciones


def _linea_opcion(atributo: str, valores: list[str]) -> str:
    """('Color', ['NEGRO', 'ARENA']) -> 'Colores disponibles: Negro, Arena.'

    Los talles (S, M, XL) se dejan tal cual; los colores y demás se capitalizan.
    """
    plural = atributo + ("es" if atributo.lower().endswith(("r", "l", "z", "n")) else "s")
    if atributo.lower().startswith("talle"):
        mostrados = valores
    else:
        mostrados = [v.title() if v.isupper() else v for v in valores]
    return f"{plural} disponibles: {', '.join(mostrados)}."


def _precios(variantes: list[dict]) -> tuple[float, float]:
    """Precio efectivo de cada variante (el promocional si existe)."""
    precios = [float(v.get("promotional_price") or v["price"]) for v in variantes if v.get("price")]
    return (min(precios), max(precios)) if precios else (0.0, 0.0)


def _variante_filtrable(atributos: list[str], variante: dict, fotos: dict[int, str]) -> dict:
    valores = variante.get("values") or []
    por_nombre = dict(zip(atributos, valores)) if len(atributos) == len(valores) else {}
    promocional = variante.get("promotional_price")
    return {
        "color": por_nombre.get("Color", ""),
        "talle": por_nombre.get("Talle", ""),
        "precio": float(promocional or variante.get("price") or 0),
        "oferta": bool(promocional),
        "imagen": fotos.get(variante.get("image_id"), ""),
    }


def producto_a_documento(producto: dict) -> Documento:
    variantes = _variantes_disponibles(producto)
    todas = variantes or producto["variants"]  # si no hay stock, igual mostramos el precio
    precio_min, precio_max = _precios(todas)
    categoria = producto["categories"][0]["name"].title() if producto["categories"] else ""
    nombre = _titulo(producto["name"])
    descripcion = normalizar_mayusculas(limpiar_html(producto["description"]))

    # Orden pensado para el modelo de embeddings: lo más identificador va primero,
    # porque el modelo solo lee los primeros 128 tokens.
    lineas = [f"{nombre}. Categoría: {categoria}." if categoria else f"{nombre}."]
    if descripcion:
        lineas.append(descripcion)
    inicio_disponibilidad = len(lineas)
    if variantes:
        for atributo, valores in _opciones(producto, variantes).items():
            lineas.append(_linea_opcion(atributo, valores))
    else:
        lineas.append("Sin stock por el momento.")
    if precio_max:
        rango = formatear_precio(precio_min)
        if precio_max != precio_min:
            rango += f" a {formatear_precio(precio_max)}"
        lineas.append(f"Precio: {rango}.")

    renglones = descripcion.splitlines()
    fotos = {i.get("id"): i["src"] for i in producto["images"]}
    return Documento(
        id=producto["id"],
        nombre=nombre,
        categoria=categoria,
        url=f"{URL_TIENDA}/productos/{producto['handle']}/",
        imagen=producto["images"][0]["src"] if producto["images"] else "",
        precio_min=precio_min,
        precio_max=precio_max,
        disponible=bool(variantes),
        texto="\n".join(lineas),
        descripcion="\n".join(r for r in renglones if " | " not in r),
        medidas="\n".join(r for r in renglones if " | " in r),  # filas de tablas
        disponibilidad="\n".join(lineas[inicio_disponibilidad:]),
        variantes=[_variante_filtrable(producto.get("attributes") or [], v, fotos) for v in variantes],
    )


def construir_documentos(ruta_crudo: Path) -> list[Documento]:
    productos = json.loads(ruta_crudo.read_text(encoding="utf-8"))
    return [producto_a_documento(p) for p in productos]
