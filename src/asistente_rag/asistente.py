"""Une todo: busca los productos y arma la respuesta. Lo usan la terminal y la web."""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from asistente_rag import abiertas, contacto, ortografia, productos, tienda, vocabulario
from asistente_rag.conversacion import Conversacion
from asistente_rag.buscador import NO_HAY_DATO, NO_HAY_PRODUCTO, _orden_talle, buscar
from asistente_rag.documentos import Documento, formatear_precio
from asistente_rag.embeddings import EmbedderLocal
from asistente_rag.filtros import COLORES, Filtros, _es_prenda as cumple_prenda, cumple, extraer, normalizar
from asistente_rag.frases import describir, frase
from asistente_rag.indice import cargar_indice, carpeta_indice

DATOS = Path(__file__).resolve().parents[2] / "data"


def foto(d: Documento, colores: tuple[str, ...]) -> str:
    """La foto de la variante del color pedido; si no hay, la principal."""
    for v in d.variantes:
        color = normalizar(v["color"])
        if colores and v.get("imagen") and all(re.search(COLORES[c], color) for c in colores):
            return v["imagen"]
    return d.imagen


def ficha_para_mostrar(d: Documento, colores: tuple[str, ...] = ()) -> dict:
    """Los datos salen del catálogo tal cual."""
    detalles = d.disponibilidad.splitlines()  # colores, talles y precio
    if colores:  # si pidió un color, los talles que se muestran son los de ese color
        talles = sorted({v["talle"] for v in d.variantes if v.get("talle")
                         and all(re.search(COLORES[c], normalizar(v.get("color") or d.nombre)) for c in colores)},
                        key=_orden_talle)
        if talles:
            detalles = [f"Talles disponibles: {', '.join(talles)}." if x.startswith("Talles disponibles") else x for x in detalles]
    return {
        "nombre": d.nombre,
        "detalles": detalles,
        "url": d.url,
        "imagen": foto(d, colores),
    }


class Asistente:
    def __init__(self, datos: Path = DATOS) -> None:
        with (datos / "documentos.jsonl").open(encoding="utf-8") as archivo:
            self.documentos = [Documento(**json.loads(linea)) for linea in archivo]
        self._por_id = {d.id: d for d in self.documentos}
        # Por defecto e5 + Qdrant; ASISTENTE_INDICE elige otra carpeta de data/ para comparar sin tocar código.
        self._indice = cargar_indice(carpeta_indice(datos))
        self._embedder = EmbedderLocal(self._indice.modelo)
        self._whatsapp = contacto.cargar(datos)
        self._tienda = tienda.cargar(datos)
        self._vocabulario = vocabulario.conocidas(self.documentos)
        self._validas = ortografia.palabras_validas(self.documentos)
        self.respondedor = None  # RespondedorModelo para las preguntas abiertas; sin él se usan las reglas
        self.contestador = productos.contestar  # se puede cambiar por uno con modelo, para comparar

    @staticmethod
    def _sin_variante(anteriores: list[Documento], filtros: Filtros) -> str:
        """Repregunta sin resultados ("¿en talle M?"): decir qué hay de lo que se venía viendo."""
        partes = []
        for d in anteriores:
            colores = {v["color"] for v in d.variantes if not filtros.colores or all(
                re.search(COLORES[c], normalizar(v["color"])) for c in filtros.colores)}
            talles = sorted({v["talle"] for v in d.variantes if v["color"] in colores}) if colores else []
            if talles:
                partes.append(f"{d.nombre}: talles {', '.join(talles)}")
        if partes:
            return f"No tenemos {describir(filtros)}. De lo que veníamos viendo hay " + "; ".join(partes) + "."
        return f"No tenemos {describir(filtros)}."

    @staticmethod
    def _saludo(pregunta: str) -> str:
        """"Hola" o "gracias": contesta una sola vez y no busca productos."""
        palabras = re.findall(r"[a-z]+", normalizar(pregunta))
        hola = {"hola", "buenas", "buen", "dia", "dias", "tardes", "noches", "hey", "que", "tal", "como", "estas", "andas"}
        gracias = {"gracias", "muchas", "muchisimas", "chau", "chao", "adios", "hasta", "luego", "listo", "genial", "perfecto",
                   "ok", "dale", "excelente", "buenisimo", "mil", "saludos", "bye"}
        if palabras and len(palabras) <= 6 and set(palabras) <= hola | gracias:
            if set(palabras) & {"gracias", "chau", "chao", "adios", "bye", "saludos"}:
                return "¡De nada! Cualquier cosa que necesites, acá estoy."
            return "¡Hola! Contame qué estás buscando: una prenda, un talle, un color, una ocasión…"
        return ""

    TIPOS = (r"\b(que|cuales) (son )?(los )?(tipos?|clases?) de (ropa|prendas?|productos?|cosas)\b"
             r"|\bque (ropa|prendas|productos|cosas) (tenes|tienen|venden|vendes|hay)\W*$|^\W*que (venden|vendes)\W*$")
    _NOMBRES_TIPOS = (  # en este orden se enumeran; solo los que hoy tienen stock
        ("pantalon", "pantalones"), ("short", "shorts"), ("pollera", "polleras"), ("remera", "remeras y musculosas"),
        ("camisa", "camisas y blusas"), ("top", "tops"), ("sweater", "sweaters"), ("campera", "camperas"),
        ("chaleco", "chalecos"), ("vestido", "vestidos"), ("mono", "monos"), ("cartera", "carteras"), ("botas", "botas"),
    )

    def _tipos_de_ropa(self, pregunta: str) -> str:
        """"¿Qué tipo de ropa tenés?": enumerar lo que hay, no mostrar productos sueltos."""
        if not re.search(self.TIPOS, normalizar(pregunta)) or extraer(pregunta).prendas:
            return ""
        hay = [nombre for prenda, nombre in self._NOMBRES_TIPOS
               if any(d.disponible and cumple_prenda(d, prenda) for d in self.documentos)]
        return f"Tenemos {', '.join(hay[:-1])} y {hay[-1]}. ¿Qué estás buscando?"

    SIMILAR = (r"\b(similar(es)?|parecid[oa]s?|algo como|alguno como|alguna como|otro(s)? como|otra como|alternativas?|"
               r"en vez de|igual(es)? a|que se parezca)\b")

    def _similares(self, pregunta: str, charla: Conversacion, inicio: float) -> dict | None:
        """"Me gusta la Musculosa Brisa, ¿tenés alguna similar?": mismos tipo de prenda, ordenados por parecido."""
        if not re.search(self.SIMILAR, normalizar(pregunta)):
            return None
        nombrados = productos.nombrados(pregunta, self.documentos)
        base = nombrados[0] if len(nombrados) == 1 else (charla.productos[0] if len(charla.productos) == 1 else None)
        if base is None:
            return None
        prendas = extraer(base.nombre).prendas  # "Musculosa Brisa" también vale por ser musculosa, aunque la categoría sea otra
        posibles = {d.id for d in self.documentos if d.id != base.id and d.disponible
                    and (d.categoria == base.categoria or (prendas and cumple(d, Filtros(prendas=prendas))))}
        if not posibles:
            return {"frase": f"No tenemos otra prenda parecida a {base.nombre} por ahora.", "whatsapp": "",
                    "productos": [], "segundos": round(time.perf_counter() - inicio, 1)}
        vector = self._embedder.embeber([base.descripcion or base.texto])[0]
        ordenados = [self._por_id[r.fragmento.id_producto] for r in self._indice.buscar_productos(vector, len(posibles), posibles)]
        if prendas:  # primero las de la misma prenda, después el resto de la categoría (cada grupo por parecido)
            ordenados.sort(key=lambda d: not cumple(d, Filtros(prendas=prendas)))
        parecidos = ordenados[:4]
        charla.productos = parecidos
        return {
            "frase": f"Parecido a {base.nombre}, te puede gustar:",
            "whatsapp": "",
            "productos": [ficha_para_mostrar(d, ()) for d in parecidos],
            "segundos": round(time.perf_counter() - inicio, 1),
        }

    @staticmethod
    def _identidad(pregunta: str) -> str:
        """"¿Sos un bot o una persona?": decirlo claro, sin mandar a nadie a ningún lado."""
        t = normalizar(pregunta)
        if re.search(r"\b(whatsapp|wasap|watsap|numero|telefono|celular)\b", t) and re.search(r"\b(bot|robot|duena|persona|humano|humana)\b", t):
            return "Ese WhatsApp es el de la tienda: ahí te atiende la dueña, no un asistente automático."
        if re.search(r"\b(sos|eres|es|hablo con|hablando con|estoy con)\b.*\b(bot|robot|persona|humano|humana|real|ia|inteligencia artificial|asistente|maquina|programa)\b"
                     r"|\b(bot|robot)\b.*\b(duena|persona|humano)\b|\b(duena|persona|humano)\b.*\b(bot|robot)\b", t):
            return ("Soy un asistente automático (un programa), no una persona. Te ayudo con el catálogo de la tienda: "
                    "prendas, talles, colores, precios y medidas. Si querés hablar con la dueña, podés escribirle por WhatsApp.")
        return ""

    def _pregunta_abierta(self, pregunta: str, charla: Conversacion, inicio: float) -> dict | None:
        """"¿Qué me recomendás para una boda?": el código elige candidatos reales y el modelo redacta."""
        filtros = extraer(pregunta)
        if filtros.marca or filtros.bebe or filtros.no_vendido or "calzado" in filtros.prendas:
            return None  # lo que no vendemos lo resuelve la búsqueda con su aviso
        base_previa = charla.filtros.prendas if charla.filtros else ()
        abierta = abiertas.detectar(pregunta, filtros, base_previa)
        if not abierta:
            return None
        posibles = abiertas.candidatos(abierta, self.documentos, filtros)
        if not posibles:
            return None
        vector = self._embedder.embeber([pregunta])[0]
        ordenados = self._indice.buscar_productos(vector, len(posibles), {d.id for d in posibles})
        lista = abiertas.variados([self._por_id[r.fragmento.id_producto] for r in ordenados])
        texto, elegidos, motivo = "", [], ""
        if self.respondedor is not None:
            hecho = self.respondedor.responder(pregunta, lista, abierta.tipo)
            texto, elegidos, motivo = hecho.texto, hecho.productos, hecho.motivo_rechazo
        usa_modelo = bool(texto)
        if not usa_modelo:  # sin modelo, o el modelo no pasó las verificaciones: respuesta de reglas
            etiqueta = abierta.etiqueta
            if abierta.tipo == "combinar":  # se cita lo que dijo, con tildes ("un pantalón negro"), no la etiqueta interna
                dicho = re.search(r"combin\w*\s+con\s+(.+?)[\s?.!]*$", pregunta, re.I)
                if dicho:
                    etiqueta = "combinar con " + dicho.group(1)
            texto = ("Estos productos tienen talle único:" if abierta.tipo == "definir"
                     else f"Para {etiqueta} te sugiero estos:")
            elegidos = lista[:4]
        if elegidos:
            charla.productos = elegidos
        return {
            "frase": texto,
            "whatsapp": "",
            "productos": [ficha_para_mostrar(d, ()) for d in elegidos],
            "segundos": round(time.perf_counter() - inicio, 1),
            "con_modelo": usa_modelo,
            "motivo": motivo,
        }

    def _pregunta_de_producto(self, pregunta: str, charla: Conversacion, inicio: float) -> dict | None:
        """"¿Qué tela es la campera roja?": se lee la ficha del producto. None si no es de eso."""
        nombrados = productos.nombrados(pregunta, self.documentos)
        if re.search(abiertas.COMBINAR, normalizar(pregunta)) or re.search(abiertas.RECOMENDAR, normalizar(pregunta)):
            return None  # "¿qué uso con la Campera Esmeralda?" es una pregunta abierta
        if not productos.es_pregunta_de_producto(pregunta, bool(nombrados)):
            return None
        filtros = extraer(pregunta)
        if not nombrados and productos.nombre_inexistente(pregunta, self.documentos):
            objetivo, aviso = [], NO_HAY_PRODUCTO + "."
        elif nombrados:
            objetivo, aviso = nombrados, ""
        elif filtros.prendas or filtros.colores:  # "¿qué tela es la campera roja?"
            objetivo = [d for d in self.documentos if cumple(d, filtros)][:4]
            aviso = "" if objetivo else NO_HAY_PRODUCTO + "."
        elif charla.productos:  # "¿qué tela es?" después de haber visto productos
            objetivo, aviso = charla.productos[:4], ""
        else:
            objetivo, aviso = [], "¿De qué producto? Decime el nombre o qué prenda es."
        respuestas = self.contestador(pregunta, objetivo)
        if respuestas:
            charla.productos = objetivo
        sin_dato = any(not r.tiene_dato for r in respuestas)
        ajuste = bool(re.search(productos.AJUSTE, normalizar(pregunta)))
        texto = aviso or "\n".join(r.texto for r in respuestas)
        con_contacto = bool(self._whatsapp) and (sin_dato or ajuste)
        if con_contacto:
            texto += "\nSi te queda alguna duda, escribile a la dueña por WhatsApp."
        return {
            "frase": texto,
            "whatsapp": self._whatsapp if con_contacto else "",
            # la foto y los talles siguen al color de la charla ("campera roja" -> "¿qué tela es?")
            "productos": [ficha_para_mostrar(r.producto, filtros.colores or charla.filtros.colores) for r in respuestas],
            "segundos": round(time.perf_counter() - inicio, 1),
        }

    def responder(self, pregunta: str, charla: Conversacion | None = None) -> dict:
        inicio = time.perf_counter()
        charla = charla if charla is not None else Conversacion()
        pregunta = ortografia.corregir(pregunta, self._validas, self._vocabulario)
        saludo = self._saludo(pregunta)
        if saludo:
            return {"frase": saludo, "whatsapp": "", "productos": [], "segundos": 0.0}
        quien = self._identidad(pregunta)
        if quien:
            return {"frase": quien, "whatsapp": self._whatsapp, "productos": [], "segundos": 0.0}
        tipos = self._tipos_de_ropa(pregunta)
        if tipos:
            return {"frase": tipos, "whatsapp": "", "productos": [], "segundos": 0.0}
        de_la_tienda = tienda.responder(pregunta, self._tienda)
        if de_la_tienda:  # envíos, pagos, local, cambios: salen de la web de la tienda
            return {
                "frase": " ".join(de_la_tienda.lineas),
                "whatsapp": self._whatsapp if de_la_tienda.contacto else "",
                "productos": [],
                "segundos": round(time.perf_counter() - inicio, 1),
            }
        parecidos = self._similares(pregunta, charla, inicio)
        if parecidos:
            return parecidos
        de_producto = self._pregunta_de_producto(pregunta, charla, inicio)
        if de_producto:
            return de_producto
        abierta = self._pregunta_abierta(pregunta, charla, inicio)
        if abierta:
            return abierta
        filtros, seguimiento = charla.completar(pregunta, extraer(pregunta))
        vector = self._embedder.embeber([pregunta])[0]
        hallado = buscar(pregunta, vector, self._indice, self.documentos, filtros=filtros, vocabulario=self._vocabulario)
        encontrados = [self._por_id[r.fragmento.id_producto] for r in hallado.resultados]
        if hallado.mensaje:  # "no tenemos", "no hay en oferta"...
            texto = hallado.mensaje + (":" if encontrados else ".")
        else:
            texto = frase(filtros, len(encontrados), hallado.total)
        if seguimiento and hallado.mensaje == NO_HAY_PRODUCTO and charla.productos:
            texto = self._sin_variante(charla.productos, filtros)
        charla.recordar(filtros, encontrados)
        if encontrados and re.search(r"\b(cuanto|cuanta|precios?|cuestan?|salen?|valen?|vale)\b", normalizar(pregunta)):
            menor = min(d.precio_min for d in encontrados)
            mayor = max(d.precio_max for d in encontrados)
            rango = f"a {formatear_precio(menor)}" if menor == mayor else f"de {formatear_precio(menor)} a {formatear_precio(mayor)}"
            texto = texto.rstrip(":") + f", {rango}:"
        sin_ficha = filtros.material == "manga larga" and not encontrados
        con_contacto = (hallado.mensaje == NO_HAY_DATO or sin_ficha) and self._whatsapp
        if con_contacto:  # lo que el catálogo no sabe, lo puede coordinar la dueña
            texto += " Para consultarlo, escribile a la dueña por WhatsApp."
        return {
            "frase": texto,
            "whatsapp": self._whatsapp if con_contacto else "",
            "productos": [ficha_para_mostrar(d, filtros.colores) for d in encontrados],
            "segundos": round(time.perf_counter() - inicio, 1),
        }
