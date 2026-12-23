"""Un modelo de lenguaje local entiende la pregunta y devuelve los mismos `Filtros` que las reglas.

El modelo **solo interpreta**: la búsqueda, los datos y los avisos siguen siendo del código.
Ollama obliga a que la salida respete el esquema JSON, y lo que igual venga raro se descarta.
"""

from __future__ import annotations

import json

import httpx

from asistente_rag.filtros import COLORES, MATERIALES, PRENDAS, Filtros, normalizar
from asistente_rag.generacion import HILOS, MODELO_OLLAMA, URL_OLLAMA

_BOOLEANOS = ("oscuro", "claro", "oferta", "destacado", "sin_dato")
_COLOR_A_RAIZ = {
    "negro": "negr", "blanco": "blanc", "azul": "azul", "rojo": "roj", "verde": "verde",
    "beige": "beige", "bordo": "bordo", "camel": "camel", "chocolate": "chocolate",
    "marron": "marron", "gris": "gris", "arena": "arena", "celeste": "celeste",
    "crudo": "crudo", "naranja": "naranja",
}

ESQUEMA = {
    "type": "object",
    "properties": {
        "prendas": {"type": "array", "items": {"type": "string", "enum": list(PRENDAS)}},
        "colores": {"type": "array", "items": {"type": "string", "enum": list(_COLOR_A_RAIZ)}},
        "material": {"type": "string", "enum": ["", *MATERIALES]},
        "talle": {"type": "string"},
        "precio_max": {"type": "number"},
        **{campo: {"type": "boolean"} for campo in _BOOLEANOS},
    },
    "required": ["prendas", "colores", "material", "talle", "precio_max", *_BOOLEANOS],
}

INSTRUCCIONES = """Sos el buscador de una tienda argentina de ropa de mujer. Convertí la pregunta de la clienta en filtros JSON. Completá SOLO lo que la pregunta pide; lo demás vacío ([], "", 0, false).
- prendas: qué productos pide. Un buzo o pulóver es "sweater". Zapatos o zapatillas son "calzado". Bikini es "malla". Cinto o gorra son "accesorio". Si pide algo para una fiesta o casamiento sin decir qué prenda: ["vestido","mono"].
- material: solo si lo nombra. "de jean" es material "jean" ("campera de jean": prendas ["campera"], material "jean").
- talle: el talle pedido, tal cual. precio_max: en pesos ("50 mil" es 50000).
- oscuro / claro: si pide tonos oscuros o claros.
- oferta: pregunta por ofertas o descuentos. destacado: pregunta por destacados.
- sin_dato: pregunta por envíos, pagos, local, horarios, cambios o Navidad, que el catálogo no responde.
Ejemplos:
"hay faldas verdes en M?" -> {"prendas":["pollera"],"colores":["verde"],"material":"","talle":"M","precio_max":0,"oscuro":false,"claro":false,"oferta":false,"destacado":false,"sin_dato":false}
"algo lindo para salir" -> {"prendas":[],"colores":[],"material":"","talle":"","precio_max":0,"oscuro":false,"claro":false,"oferta":false,"destacado":false,"sin_dato":false}"""


def a_filtros(datos: dict) -> Filtros:
    """Valida lo que devolvió el modelo: solo pasan valores que el código conoce."""
    prendas = tuple(dict.fromkeys(p for p in datos.get("prendas", []) if p in PRENDAS))
    colores = (_COLOR_A_RAIZ.get(normalizar(str(c))) for c in datos.get("colores", []))
    material = datos.get("material", "")
    precio = datos.get("precio_max", 0)
    return Filtros(
        prendas=prendas,
        colores=tuple(dict.fromkeys(c for c in colores if c in COLORES)),
        material=material if material in MATERIALES else "",
        talle=normalizar(str(datos.get("talle", ""))).strip(),
        precio_max=float(precio) if isinstance(precio, (int, float)) and precio > 0 else 0.0,
        **{campo: datos.get(campo) is True for campo in _BOOLEANOS},
    )


def extraer_con_modelo(pregunta: str, modelo: str = MODELO_OLLAMA) -> Filtros:
    """Necesita `ollama serve` corriendo."""
    respuesta = httpx.post(
        f"{URL_OLLAMA}/api/chat",
        json={
            "model": modelo,
            "messages": [
                {"role": "system", "content": INSTRUCCIONES},
                {"role": "user", "content": pregunta},
            ],
            "format": ESQUEMA,
            "stream": False,
            "think": False,
            "keep_alive": "2m",
            "options": {"temperature": 0, "num_predict": 200, "num_thread": HILOS},
        },
        timeout=180,
    )
    respuesta.raise_for_status()
    try:
        return a_filtros(json.loads(respuesta.json()["message"]["content"]))
    except (json.JSONDecodeError, TypeError, AttributeError):
        return Filtros()  # respuesta ilegible: se busca solo por significado
