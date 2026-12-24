"""Agente con herramientas (solo lectura del catálogo), para medirlo contra el asistente por reglas.

Qué cambia respecto de `asistente.py`: allá el CÓDIGO decide el camino (reglas); acá lo decide el
MODELO: mira la pregunta, elige una herramienta y sus argumentos (tool calling), lee el resultado y
decide si llama otra o ya contesta. Se repite hasta que contesta o se queda sin pasos.

Las herramientas solo consultan (buscar, ver ficha, datos de la tienda, derivar al WhatsApp): no
modifican nada. Y la respuesta final pasa por las mismas barandas que el resto del proyecto:
- solo puede nombrar productos que las herramientas devolvieron,
- ningún número que no esté en lo que devolvieron las herramientas o en la pregunta,
- si no usó ninguna herramienta, no puede hablar de productos ni precios.
Si algo falla (o Ollama no responde) se usa la respuesta del asistente por reglas.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field

import httpx

from asistente_rag import abiertas, productos, tienda
from asistente_rag.asistente import Asistente, ficha_para_mostrar
from asistente_rag.buscador import buscar
from asistente_rag.conversacion import Conversacion
from asistente_rag.documentos import Documento
from asistente_rag.filtros import Filtros, extraer, normalizar
from asistente_rag.generacion import MODELO_OLLAMA, URL_OLLAMA

MAX_PASOS = 4  # llamadas a herramientas por pregunta
MEMORIA = 6  # mensajes de la charla que se le muestran al modelo

INSTRUCCIONES = (
    "Sos el asistente automático de Pola Outfits, una tienda argentina de ropa de mujer. Hablás en español "
    "rioplatense, amable y breve (máximo 3 oraciones).\n"
    "REGLAS:\n"
    "1. Para cualquier pregunta sobre prendas, talles, colores, precios o medidas, primero llamá a una herramienta. "
    "Nunca contestes de memoria.\n"
    "2. Usá SOLO lo que devuelven las herramientas. No inventes productos, precios, materiales ni medidas.\n"
    "3. Si la herramienta dice que no hay, decí que no lo tenemos. No ofrezcas otra cosa que no haya devuelto.\n"
    "4. En buscar_productos poné siempre la prenda y el color en sus campos (no solo en consulta). "
    "Para ocasiones o 'qué combina con...' usá sugerir. Para medidas usá ver_medidas. Para tela o material, ver_ficha.\n"
    "5. Si preguntan por envíos, pagos, cuotas, cambios o el local, usá datos_tienda.\n"
    "6. Si piden hablar con una persona o con la dueña, usá derivar_whatsapp.\n"
    "7. Si preguntan si sos un bot o una persona: sos un asistente automático.\n"
    "8. Nombrá los productos tal cual los devolvió la herramienta. Las tarjetas con foto y enlace se muestran solas."
)

HERRAMIENTAS = [
    {"type": "function", "function": {
        "name": "buscar_productos",
        "description": "Busca productos del catálogo. Usala para cualquier pedido de prendas (con o sin color, talle o precio).",
        "parameters": {"type": "object", "properties": {
            "consulta": {"type": "string", "description": "Lo que pidió la clienta, en pocas palabras"},
            "prenda": {"type": "string", "description": "Tipo de prenda: pantalón, jean, campera, remera, vestido, camisa, pollera, short, cartera..."},
            "color": {"type": "string", "description": "Color pedido, si lo dijo"},
            "talle": {"type": "string", "description": "Talle pedido (S, M, L, XL, 32, 40...), si lo dijo"},
            "precio_max": {"type": "number", "description": "Precio máximo en pesos, si lo dijo"},
        }, "required": ["consulta"]}}},
    {"type": "function", "function": {
        "name": "ver_ficha",
        "description": "Devuelve la descripción y las medidas de UN producto (tela, composición, medidas por talle).",
        "parameters": {"type": "object", "properties": {
            "nombre": {"type": "string", "description": "Nombre exacto del producto, como lo devolvió buscar_productos"}},
            "required": ["nombre"]}}},
    {"type": "function", "function": {
        "name": "sugerir",
        "description": "Sugiere prendas para una ocasión (boda, Navidad, oficina, salir) o para combinar con otra prenda (\"qué combina con un pantalón negro\"), o recomienda en general. Devuelve candidatos reales del catálogo.",
        "parameters": {"type": "object", "properties": {
            "pedido": {"type": "string", "description": "El pedido tal cual lo dijo la clienta"}},
            "required": ["pedido"]}}},
    {"type": "function", "function": {
        "name": "ver_medidas",
        "description": "Medida exacta de UN producto (busto, cintura, cadera, largo, hombro) en un talle. Usala para cualquier pregunta de medidas; no las leas de la ficha.",
        "parameters": {"type": "object", "properties": {
            "nombre": {"type": "string", "description": "Nombre exacto del producto"},
            "talle": {"type": "string", "description": "Talle (S, M, L, XL, 40...), si lo dijo"},
            "medida": {"type": "string", "description": "busto, cintura, cadera, largo u hombro, si lo dijo"}},
            "required": ["nombre"]}}},
    {"type": "function", "function": {
        "name": "datos_tienda",
        "description": "Datos de la tienda: envíos, medios de pago, cuotas, descuentos, cambios y devoluciones, local, cómo comprar.",
        "parameters": {"type": "object", "properties": {
            "tema": {"type": "string", "description": "Qué quiere saber, por ejemplo 'envíos', 'cuotas', 'cambios', 'local'"}},
            "required": ["tema"]}}},
    {"type": "function", "function": {
        "name": "derivar_whatsapp",
        "description": "Pasa a la clienta al WhatsApp de la tienda, donde la atiende la dueña. Usala si pide hablar con una persona o si no hay forma de resolverlo.",
        "parameters": {"type": "object", "properties": {}}}},
]


@dataclass
class Corrida:
    """Lo que pasó en una pregunta: sirve para verificar y para mostrar los pasos."""
    pasos: list[dict] = field(default_factory=list)
    vistos: set[str] = field(default_factory=set)  # productos que devolvió alguna herramienta
    ultimos: list[Documento] = field(default_factory=list)  # resultado de la última búsqueda
    textos: list[str] = field(default_factory=list)  # todo lo que devolvieron las herramientas
    whatsapp: bool = False


class Agente:
    def __init__(self, asistente: Asistente, modelo: str | None = None, hilos: int = 3) -> None:
        modelo = modelo or os.environ.get("ASISTENTE_MODELO_AGENTE", MODELO_OLLAMA)
        self.a = asistente
        self.modelo, self.hilos = modelo, hilos
        self._por_nombre = {d.nombre: d for d in asistente.documentos}
        self._por_norm = {normalizar(d.nombre): d for d in asistente.documentos}
        self.rechazos: list[str] = []
        self.tiempos: list[float] = []

    # --- herramientas -----------------------------------------------------------------------
    def _buscar(self, c: Corrida, consulta: str = "", prenda: str = "", color: str = "", talle: str = "",
                precio_max: float = 0, **_) -> str:
        base = extraer(f"{prenda} {color}".strip() or consulta)
        filtros = Filtros(
            prendas=base.prendas, colores=base.colores, material=base.material, oscuro=base.oscuro, claro=base.claro,
            talle=normalizar(str(talle or "")), precio_max=float(precio_max or 0),
            marca=base.marca, bebe=base.bebe, no_vendido=base.no_vendido, estampado=base.estampado,
        )
        texto = consulta or f"{prenda} {color}"
        vector = self.a._embedder.embeber([texto])[0]
        r = buscar(texto, vector, self.a._indice, self.a.documentos, 4, filtros, self.a._vocabulario)
        docs = [self.a._por_id[x.fragmento.id_producto] for x in r.resultados]
        c.ultimos = docs
        c.vistos |= {d.nombre for d in docs}
        if not docs:
            return json.dumps({"resultado": r.mensaje or "No tenemos ese producto en la tienda aún"}, ensure_ascii=False)
        return json.dumps({"aviso": r.mensaje, "productos": [
            {"nombre": d.nombre, "detalle": d.disponibilidad.replace("\n", " ")} for d in docs]}, ensure_ascii=False)

    def _ficha(self, c: Corrida, nombre: str = "", **_) -> str:
        d = self._por_nombre.get(nombre) or self._por_norm.get(normalizar(nombre))
        if d is None:
            return json.dumps({"error": "No existe un producto con ese nombre. Buscalo primero con buscar_productos."}, ensure_ascii=False)
        c.vistos.add(d.nombre)
        c.ultimos = c.ultimos or [d]
        return json.dumps({"nombre": d.nombre, "descripcion": d.descripcion[:1200], "medidas": (d.medidas or "")[:900],
                           "detalle": d.disponibilidad.replace("\n", " ")}, ensure_ascii=False)

    def _sugerir(self, c: Corrida, pedido: str = "", **_) -> str:
        filtros = extraer(pedido)
        abierta = abiertas.detectar(pedido, filtros)
        if abierta is None:
            return json.dumps({"resultado": "No hay forma de sugerir con ese pedido. Probá con buscar_productos."}, ensure_ascii=False)
        posibles = abiertas.candidatos(abierta, self.a.documentos, filtros)
        if not posibles:
            return json.dumps({"resultado": "No hay candidatos en el catálogo."}, ensure_ascii=False)
        vector = self.a._embedder.embeber([pedido])[0]
        ordenados = self.a._indice.buscar_productos(vector, len(posibles), {d.id for d in posibles})
        docs = abiertas.variados([self.a._por_id[r.fragmento.id_producto] for r in ordenados])[:4]
        c.ultimos = docs
        c.vistos |= {d.nombre for d in docs}
        return json.dumps({"productos": [{"nombre": d.nombre, "detalle": d.disponibilidad.replace("\n", " "),
                                          "descripcion": d.descripcion[:160]} for d in docs]}, ensure_ascii=False)

    def _medidas(self, c: Corrida, nombre: str = "", talle: str = "", medida: str = "", **_) -> str:
        d = self._por_nombre.get(nombre) or self._por_norm.get(normalizar(nombre))
        if d is None:
            return json.dumps({"error": "No existe un producto con ese nombre."}, ensure_ascii=False)
        c.vistos.add(d.nombre)
        c.ultimos = c.ultimos or [d]
        pregunta = (f"¿Cuánto mide de contorno {medida} del {d.nombre} en talle {talle}?" if medida or talle
                    else f"¿Qué medidas tiene el {d.nombre}?")
        # La lectura de tablas la hace el código: el modelo se equivocaba de columna (medido el 23/12/2026).
        r = productos.contestar(pregunta, [d])[0]
        return json.dumps({"resultado": r.texto, "tiene_dato": r.tiene_dato}, ensure_ascii=False)

    def _tienda(self, c: Corrida, tema: str = "", **_) -> str:
        r = tienda.responder(tema, self.a._tienda)
        if r is None:
            return json.dumps({"resultado": "No tengo ese dato. Derivá a la clienta al WhatsApp."}, ensure_ascii=False)
        c.whatsapp = c.whatsapp or r.contacto
        return json.dumps({"resultado": " ".join(r.lineas)}, ensure_ascii=False)

    def _derivar(self, c: Corrida, **_) -> str:
        c.whatsapp = True
        return json.dumps({"resultado": "Listo: se le muestra el botón de WhatsApp de la tienda."}, ensure_ascii=False)

    def _ejecutar(self, c: Corrida, nombre: str, args: dict) -> str:
        funciones = {"buscar_productos": self._buscar, "ver_ficha": self._ficha, "sugerir": self._sugerir, "ver_medidas": self._medidas, "datos_tienda": self._tienda,
                     "derivar_whatsapp": self._derivar}
        if nombre not in funciones:
            return json.dumps({"error": f"No existe la herramienta {nombre}"}, ensure_ascii=False)
        try:
            salida = funciones[nombre](c, **(args or {}))
        except TypeError as e:  # argumentos mal armados por el modelo
            salida = json.dumps({"error": f"Argumentos inválidos: {e}"}, ensure_ascii=False)
        c.textos.append(salida)
        return salida

    @staticmethod
    def _llamada_en_texto(texto: str) -> list[dict]:
        """A veces el modelo escribe la llamada como texto ("datos_tienda {"tema": "envíos"}") en vez de ejecutarla."""
        nombres = {h["function"]["name"] for h in HERRAMIENTAS}
        m = re.match(r"\s*<?(?:tool_call>)?\s*(\w+)\s*[\n:(]?\s*(\{.*\})?\s*\)?", texto, re.DOTALL)
        if not m or m.group(1).lower() not in nombres:
            return []
        try:
            args = json.loads(m.group(2)) if m.group(2) else {}
        except json.JSONDecodeError:
            return []
        return [{"function": {"name": m.group(1).lower(), "arguments": args}}]

    # --- modelo -----------------------------------------------------------------------------
    def _chat(self, mensajes: list[dict]) -> dict:
        r = httpx.post(f"{URL_OLLAMA}/api/chat", json={
            "model": self.modelo, "messages": mensajes, "tools": HERRAMIENTAS, "stream": False, "think": False,
            "keep_alive": "2m", "options": {"temperature": 0, "num_predict": 350, "num_thread": self.hilos},
        }, timeout=180)
        r.raise_for_status()
        return r.json()["message"]

    # --- barandas ---------------------------------------------------------------------------
    def _verificar(self, pregunta: str, texto: str, c: Corrida) -> str:
        """"" si la respuesta es aceptable; si no, el motivo del rechazo."""
        if not texto.strip():
            return "respuesta vacía"
        t = normalizar(texto)
        if re.search(r"buscar_productos|ver_ficha|datos_tienda|derivar_whatsapp|tool_call|\{\"", t) or len(t.split()) < 3:
            return "escribió una herramienta o texto sin sentido en vez de contestar"
        nombrados = {d.nombre for d in self.a.documentos if normalizar(d.nombre) in t}
        ajenos = nombrados - c.vistos
        if ajenos:
            return f"nombra productos que ninguna herramienta devolvió: {sorted(ajenos)}"
        permitido = normalizar(pregunta + " " + " ".join(c.textos))
        numeros = {n.strip(".,") for n in re.findall(r"\d[\d.,]*", texto)}
        sin_respaldo = sorted(n for n in numeros if n not in re.findall(r"\d[\d.,]*", permitido) and n.replace(".", "") not in permitido.replace(".", ""))
        if sin_respaldo:
            return f"números sin respaldo: {sin_respaldo}"
        if not c.pasos and (nombrados or numeros):
            return "habló de productos o números sin usar herramientas"
        if re.search(r"\bingl[eé]s\b|\b(the|and|with|both)\b", t):
            return "palabras en inglés"
        return ""

    # --- punto de entrada ---------------------------------------------------------------------
    def responder(self, pregunta: str, charla: Conversacion | None = None) -> dict:
        inicio = time.perf_counter()
        charla = charla if charla is not None else Conversacion()
        historia: list[dict] = getattr(charla, "mensajes", [])
        c = Corrida()
        mensajes = [{"role": "system", "content": INSTRUCCIONES}, *historia[-MEMORIA:], {"role": "user", "content": pregunta}]
        final, motivo = "", ""
        try:
            for _ in range(MAX_PASOS + 1):
                m = self._chat(mensajes)
                llamadas = m.get("tool_calls") or self._llamada_en_texto(m.get("content") or "")
                if not llamadas:
                    final = (m.get("content") or "").strip()
                    break
                mensajes.append({"role": "assistant", "content": m.get("content", ""), "tool_calls": llamadas})
                for ll in llamadas:
                    f = ll["function"]
                    args = f.get("arguments") or {}
                    salida = self._ejecutar(c, f["name"], args if isinstance(args, dict) else {})
                    c.pasos.append({"herramienta": f["name"], "argumentos": args, "salida": salida[:200]})
                    mensajes.append({"role": "tool", "content": salida, "tool_name": f["name"]})
            else:
                motivo = "se pasó de pasos"
        except (httpx.HTTPError, KeyError, ValueError) as e:
            motivo = f"error del modelo: {type(e).__name__}"
        if not motivo:
            motivo = self._verificar(pregunta, final, c)
        if motivo:  # baranda: se usa la respuesta por reglas, que no inventa
            self.rechazos.append(motivo)
            r = self.a.responder(pregunta, charla)
            r.update({"agente": False, "motivo": motivo, "pasos": c.pasos})
            self.tiempos.append(round(time.perf_counter() - inicio, 1))
            return r
        mencionados = [d for d in self.a.documentos if normalizar(d.nombre) in normalizar(final) and d.nombre in c.vistos]
        mostrar = mencionados or c.ultimos
        charla.mensajes = (historia + [{"role": "user", "content": pregunta}, {"role": "assistant", "content": final}])[-MEMORIA:]
        if mostrar:
            charla.productos = mostrar[:4]
        segundos = round(time.perf_counter() - inicio, 1)
        self.tiempos.append(segundos)
        return {"frase": final, "whatsapp": self.a._whatsapp if c.whatsapp else "",
                "productos": [ficha_para_mostrar(d, ()) for d in mostrar[:4]], "segundos": segundos,
                "agente": True, "pasos": c.pasos}
