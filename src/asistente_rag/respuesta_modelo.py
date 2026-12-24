"""El modelo de lenguaje contesta preguntas abiertas **solo con productos reales** y el código lo verifica.

Barandas (las pone el código, no el modelo):
- el modelo recibe una lista de productos y debe elegir entre ellos, con su nombre exacto;
- si nombra un producto que no está en la lista, o uno de la tienda que no se le dio, se descarta;
- si menciona un número que no está en las fichas, o habla de envíos, cuotas, ofertas o stock, se descarta;
- si se descarta (o Ollama no responde) se usa la respuesta de reglas.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

import httpx

from asistente_rag.documentos import Documento
from asistente_rag.filtros import normalizar
from asistente_rag.generacion import RedactorOllama

ESQUEMA = {
    "type": "object",
    "properties": {"texto": {"type": "string"}, "productos": {"type": "array", "items": {"type": "string"}}},
    "required": ["texto", "productos"],
}
INSTRUCCIONES = (
    "Sos la vendedora de Pola Outfits, una tienda de ropa de mujer argentina. La clienta te hace una pregunta "
    "y te damos una lista de productos reales de la tienda. Reglas: "
    "(1) recomendá SOLO productos de la lista, con su nombre exacto; "
    "(2) elegí entre 2 y 4 que de verdad sirvan para lo que pide y decí en una frase por qué; "
    "si no pide una prenda concreta, elegí de tipos distintos (por ejemplo un vestido y una remera, no dos vestidos); "
    "(3) usá solo datos que estén en la lista (no inventes materiales, colores, talles ni precios); "
    "(4) si ninguno sirve, devolvé productos vacío y decile con sinceridad que no tenés algo adecuado; "
    "(5) no hables de envíos, cuotas, ofertas ni stock; "
    "(6) hablale directo a la clienta, de vos (nunca digas 'la clienta'), cálida, máximo 3 frases cortas; "
    "(7) nombrá cada producto que recomendás dentro del texto y explicá por qué sirve; "
    "no repitas la pregunta ni hables de la lista. "
    'Respondé en JSON: {"texto": "...", "productos": ["nombre exacto", ...]}.'
)
INSTRUCCIONES_DEFINIR = (
    "Sos la vendedora de Pola Outfits, una tienda de ropa de mujer argentina. La clienta pregunta qué es el "
    "'talle único'. Explicalo en una frase (es un solo talle pensado para que le quede bien a distintos cuerpos) "
    "y nombrá, con su nombre exacto, los productos de la lista que lo tienen. No inventes nada más, no hables de "
    "envíos, cuotas ni ofertas, hablale de vos, máximo 3 frases cortas. "
    'Respondé en JSON: {"texto": "...", "productos": ["nombre exacto", ...]}.'
)
EJEMPLO = [  # un caso inventado (con productos que no existen) para mostrar el tono y el formato
    {"role": "user", "content": "Productos:\n- Vestido Ejemplo: Vestido largo de lino, fresco. Colores: Verde.\n"
     "- Remera Ejemplo: Remera básica de algodón. Colores: Blanco.\n- Campera Ejemplo: Campera de abrigo. Colores: Negro.\n\n"
     "Pregunta de la clienta: ¿Qué me recomendás para un día de calor?"},
    {"role": "assistant", "content": json.dumps({
        "texto": "Para el calor te recomiendo el Vestido Ejemplo, que es de lino y muy fresco, o la Remera Ejemplo, "
                 "básica y de algodón, fácil de combinar.",
        "productos": ["Vestido Ejemplo", "Remera Ejemplo"]}, ensure_ascii=False)},
]
# Características concretas de una prenda: si el modelo las nombra, tienen que estar en la ficha del producto.
ATRIBUTOS = (r"lino|algodon|poliester|rayon|viscosa|elast|forrad|gabardina|jean|denim|cuero|poplin|bengalina|neoprene|"
             r"nylon|seda|lana|lurex|brillo|estamp|print|bordad|plisad|volado|cruzad|mangas?\b|escote|bolsillo|"
             r"capucha|cierre|boton|tul|encaje|tencel|satin|crochet|tejid|silver|stretch|lycra")
PROHIBIDO = re.compile(r"envio|cuota|descuento|oferta|gratis|stock|devoluci|transferencia", re.I)
INGLES = re.compile(r"\b(both|the|and|with|ideal for|recommend|you|your)\b", re.I)  # un modelo chico a veces se pasa al inglés


TUTEO = {"puedes": "podés", "tienes": "tenés", "quieres": "querés", "prefieres": "preferís", "buscas": "buscás",
         "necesitas": "necesitás"}


def voseo(texto: str) -> str:
    """El modelo a veces tutea ("puedes"); la tienda habla en voseo. Cambio de palabras sueltas, sin tocar nada más."""
    def cambiar(m: re.Match) -> str:
        nueva = TUTEO[m.group(0).lower()]
        return nueva.capitalize() if m.group(0)[0].isupper() else nueva
    return re.sub(r"\b(" + "|".join(TUTEO) + r")\b", cambiar, texto, flags=re.IGNORECASE)


def _numeros(texto: str) -> set[str]:
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", texto)}


def ficha_corta(d: Documento) -> str:
    descripcion = " ".join(d.descripcion.split())[:230]
    colores = sorted({v["color"].title() for v in d.variantes if v["color"]})
    return f"- {d.nombre}: {descripcion} Colores: {', '.join(colores) or 'sin dato'}."


@dataclass
class Resultado:
    texto: str
    productos: list[Documento]
    motivo_rechazo: str = ""  # vacío si el modelo contestó bien


@dataclass
class RespondedorModelo:
    redactor: RedactorOllama = field(default_factory=lambda: RedactorOllama(max_tokens=260))
    todos: list[Documento] = field(default_factory=list)  # catálogo entero, para detectar nombres de afuera
    tiempos: list[float] = field(default_factory=list)
    rechazos: list[str] = field(default_factory=list)

    def responder(self, pregunta: str, candidatos: list[Documento], tipo: str = "recomendar") -> Resultado:
        fichas = "\n".join(ficha_corta(d) for d in candidatos)
        definir = tipo == "definir"
        mensajes = [
            {"role": "system", "content": INSTRUCCIONES_DEFINIR if definir else INSTRUCCIONES},
            *([] if definir else EJEMPLO),
            {"role": "user", "content": f"Productos:\n{fichas}\n\nPregunta de la clienta: {pregunta}"},
        ]
        inicio = time.perf_counter()
        try:
            crudo = self.redactor.redactar(mensajes, ESQUEMA)
        except httpx.HTTPError:
            return Resultado("", [], "Ollama no respondió")
        finally:
            self.tiempos.append(time.perf_counter() - inicio)
        resultado = self.verificar(crudo, candidatos, pregunta)
        if resultado.motivo_rechazo:
            self.rechazos.append(f"{pregunta} -> {resultado.motivo_rechazo}: {crudo[:160]}")
        return resultado

    def verificar(self, crudo: str, candidatos: list[Documento], pregunta: str = "") -> Resultado:
        try:
            datos = json.loads(re.sub(r"(?s)<think>.*?</think>", "", crudo).strip())
            texto, nombres = str(datos["texto"]).strip(), list(datos["productos"])
        except (ValueError, KeyError, TypeError):
            return Resultado("", [], "no es JSON válido")
        por_nombre = {normalizar(d.nombre): d for d in candidatos}
        elegidos = []
        for n in nombres:
            producto = por_nombre.get(normalizar(re.sub(r"\s*\([^)]*\)\s*$", "", str(n))))
            if producto is None:
                return Resultado("", [], f"producto fuera de la lista: {n}")
            if producto not in elegidos:
                elegidos.append(producto)
        propios = {normalizar(d.nombre) for d in candidatos} | {
            normalizar(d.nombre) for d in self.todos if normalizar(d.nombre) in normalizar(pregunta)}  # el que nombró la clienta
        for d in self.todos:  # nombra algo de la tienda que no se le dio
            if normalizar(d.nombre) not in propios and normalizar(d.nombre) in normalizar(texto):
                return Resultado("", [], f"menciona un producto que no estaba en la lista: {d.nombre}")
        if not texto or len(texto) > 600:
            return Resultado("", [], "texto vacío o demasiado largo")
        if INGLES.search(texto):
            return Resultado("", [], "palabras en inglés")
        if PROHIBIDO.search(texto):
            return Resultado("", [], "habla de envíos, cuotas u ofertas")
        permitidos = _numeros(pregunta)
        for d in candidatos:
            permitidos |= _numeros(ficha_corta(d))
        respaldo = normalizar(" ".join(f"{d.nombre} {d.descripcion}" for d in elegidos))
        respaldo += " " + normalizar(pregunta)  # lo que dijo la clienta ("jean azul") también vale
        for m in re.finditer(ATRIBUTOS, normalizar(texto)):
            if not re.search(m.group(0), respaldo):
                return Resultado("", [], f"dice «{m.group(0)}» y no está en la ficha de lo que recomienda")
        if not _numeros(texto) <= permitidos:
            return Resultado("", [], "números que no están en las fichas")
        return Resultado(voseo(texto), elegidos)
