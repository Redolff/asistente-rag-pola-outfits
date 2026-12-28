"""Mide las preguntas de Fede (`preguntas_modelo.json`) con criterios automáticos, con o sin modelo.

Criterios por pregunta (`criterios`): aceptables (todo producto devuelto debe ser de esos tipos y tiene que
haber al menos uno), solo (exactamente esos productos), sin_productos, contiene (palabras en la frase),
whatsapp, talle, mas_baratos, uno_de, categorias_distintas, precio_en_frase.
Lo que NO se mide solo: si suena natural y si la explicación es buena. Eso se lee (se imprime todo).

Correr con:  uv run python scripts/13_evaluar_abiertas.py [--modelo]   (--modelo necesita Ollama prendido)
"""

import json
import re
import sys
from pathlib import Path

from asistente_rag.agente import Agente
from asistente_rag.asistente import Asistente
from asistente_rag.conversacion import Conversacion
from asistente_rag.filtros import _es_prenda, normalizar
from asistente_rag.respuesta_modelo import RespondedorModelo

RAIZ = Path(__file__).resolve().parent.parent


RELLENO = set("""para ideal perfecto perfecta ideales perfectos recomiendo recomendar sugiero opcion opciones estilo look looks
quedan queda combinar combina combinarlo combinarla algo aqui estos estas este esta entre tambien ademas muy mucho
puede puedes pueden sobre cada como cuando donde porque pero porque otro otra otros otras tiene tienen siempre
cualquier ocasion ocasiones momento momentos prenda prendas producto productos elegancia elegante comodidad comodo
comoda lugar lleva llevar usar usarlo usarla armar conjunto conjuntos outfit outfits casual versatil facil sirve
sirven funciona fresco fresca frescura liviano liviana ligero ligera suave suaves natural noche dias tarde manana
clasico clasica moderno moderna sofisticado sofisticada sofisticados toque detalle detalles diseno acompanar
acompana acompanan resalta realza personalidad confianza seguridad""".split())


def palabras(t: str) -> set[str]:
    return set(re.findall(r"[a-z]+|\d+", normalizar(t)))


def revisar(c: dict, r: dict, por_nombre: dict) -> list[str]:
    fallas = []
    docs = [por_nombre[p["nombre"]] for p in r["productos"]]
    if c.get("solo_de"):
        fuera = [d.nombre for d in docs if d.nombre not in c["solo_de"]]
        if fuera:
            fallas.append(f"fuera de lo esperado: {fuera}")
        if not docs and not c.get("permite_vacio"):
            fallas.append("no mostró ningún producto")
    if c.get("incluye") and not set(c["incluye"]) <= {d.nombre for d in docs}:
        fallas.append(f"falta mostrar {sorted(set(c['incluye']) - {d.nombre for d in docs})}")
    for grupo in c.get("uno_de", []):  # al menos uno de cada grupo (p. ej. un short y una pollera)
        if not set(grupo) & {d.nombre for d in docs}:
            fallas.append(f"no muestra ninguno de {grupo}")
    if c.get("precio_max"):
        caros = [d.nombre for d in docs if not any(0 < v["precio"] < c["precio_max"] for v in d.variantes)]
        if caros or (not docs and not c.get("permite_vacio")):
            fallas.append(f"no son menores a {c['precio_max']}: {caros}")
    if c.get("color"):
        # el color y el talle tienen que estar en la misma variante
        def _v(d):
            return any(re.search(c["color"], normalizar(v["color"] or d.nombre))
                       and (not c.get("talle") or normalizar(v["talle"]) == normalizar(c["talle"])) for v in d.variantes)
        sin = [d.nombre for d in docs if not _v(d)]
        if sin or (not docs and not c.get("permite_vacio")):
            fallas.append(f"sin color {c['color']}: {sin}")
    if c.get("mas_caros"):
        caros = {d.nombre for d in sorted(por_nombre.values(), key=lambda d: -d.precio_max)[: c["mas_caros"]]}
        if not docs or any(d.nombre not in caros for d in docs):
            fallas.append("no son de los más caros")
    if c.get("sin_productos") and docs:
        fallas.append("mostró productos")
    if c.get("aceptables"):
        if not docs and not c.get("permite_vacio"):
            fallas.append("no mostró ningún producto")
        malos = [d.nombre for d in docs if not any(_es_prenda(d, p) for p in c["aceptables"])]
        if malos:
            fallas.append(f"fuera de tipo: {malos}")
    if c.get("solo") and {d.nombre for d in docs} != set(c["solo"]):
        fallas.append(f"productos {sorted(d.nombre for d in docs)} en vez de {sorted(c['solo'])}")
    if c.get("contiene") and not all(palabras(x) <= palabras(r["frase"]) for x in c["contiene"]):
        fallas.append(f"falta {c['contiene']}")
    if c.get("whatsapp") and not r["whatsapp"]:
        fallas.append("sin WhatsApp")
    if c.get("talle") and not c.get("color"):
        sin = [d.nombre for d in docs if not any(normalizar(v["talle"]) == normalizar(c["talle"]) for v in d.variantes)]
        if sin or not docs:
            fallas.append(f"sin talle {c['talle']}: {sin}")
    if c.get("mas_baratos"):
        baratos = {d.nombre for d in sorted(por_nombre.values(), key=lambda d: d.precio_min)[: c["mas_baratos"]]}
        if not docs or any(d.nombre not in baratos for d in docs):
            fallas.append("no son de los más baratos")
    if c.get("orden_precio") and [d.precio_min for d in docs] != sorted(d.precio_min for d in docs):
        fallas.append("no están ordenados de menor a mayor precio")
    if c.get("sin_el_nombrado") and any(d.nombre in c["sin_el_nombrado"] for d in docs):
        fallas.append("se muestra el mismo producto que se pidió parecido")
    if c.get("no_contiene") and any(normalizar(x) in normalizar(r["frase"]) for x in c["no_contiene"]):
        fallas.append(f"dice algo que no corresponde: {c['no_contiene']}")
    if c.get("categorias_distintas") and len({d.categoria for d in docs}) < c["categorias_distintas"]:
        fallas.append("todos del mismo tipo")
    if c.get("precio_en_frase") and "$" not in r["frase"]:
        fallas.append("la frase no dice el precio")
    return fallas


def main() -> None:
    con_modelo = "--modelo" in sys.argv
    asistente = Asistente()
    respondedor = None
    if con_modelo:
        respondedor = RespondedorModelo(todos=asistente.documentos)
        asistente.respondedor = respondedor
    por_nombre = {d.nombre: d for d in asistente.documentos}
    agente = Agente(asistente) if "--agente" in sys.argv else None  # el modelo elige herramientas (ver agente.py)
    responder = agente.responder if agente else asistente.responder
    archivos = [a for a in sys.argv[1:] if not a.startswith("--")]
    charlas = json.loads((RAIZ / "evaluaciones" / (archivos[0] if archivos else "preguntas_modelo.json")).read_text(encoding="utf-8"))
    por_grupo: dict[str, list[bool]] = {}
    abiertas_ok = abiertas_total = con_modelo_usado = con_calidad_mala = 0
    for charla in charlas:
        memoria = Conversacion()
        for t in charla["turnos"]:
            r = responder(t["pregunta"], memoria)
            f = revisar(t["criterios"], r, por_nombre)
            por_grupo.setdefault(charla["grupo"], []).append(not f)
            marca = "modelo" if r.get("con_modelo") else ("reglas" if "con_modelo" in r else "      ")
            if "agente" in r:
                marca = "agente" if r["agente"] else "reglas*"  # reglas*: el agente fue rechazado y contestó el código
            print(f"{'OK ' if not f else 'MAL'} [{charla['nombre']}|{marca}] {t['pregunta']}")
            print(f"      {r['frase'].splitlines()[0][:300]}  {[p['nombre'] for p in r['productos']]}")
            if "con_modelo" in r:
                abiertas_total += 1
                abiertas_ok += not f
                con_modelo_usado += r["con_modelo"]
            calidad = []
            if "con_modelo" in r and r["con_modelo"]:
                if re.search(r"clienta|lista de productos|sigo con", normalizar(r["frase"])):
                    calidad.append("habla en tercera persona o de la lista")
                if r["productos"] and not any(normalizar(p["nombre"]) in normalizar(r["frase"]) for p in r["productos"]):
                    calidad.append("no nombra ningún producto elegido")
                if len(r["frase"].split()) < 12:
                    calidad.append("explicación demasiado corta")
                con_calidad_mala += bool(calidad)
            if r.get("con_modelo"):
                respaldo = set(re.findall(r"[a-z]{5,}", normalizar(" ".join(
                    por_nombre[p["nombre"]].nombre + " " + por_nombre[p["nombre"]].descripcion for p in r["productos"]) + " " + t["pregunta"])))
                sin = sorted(w for w in set(re.findall(r"[a-z]{5,}", normalizar(r["frase"]))) - respaldo - RELLENO)
                if sin:
                    print(f"      ? sin respaldo en la ficha: {sin}")
            for x in f:
                print(f"      ! {x}")
            for x in calidad:
                print(f"      ~ calidad: {x}")
            for paso in r.get("pasos", []):
                print(f"      > {paso['herramienta']}({json.dumps(paso['argumentos'], ensure_ascii=False)})")
            if r.get("motivo"):
                print(f"      (modelo descartado: {r['motivo']})")
    print()
    for g, v in por_grupo.items():
        print(f"{g}: {sum(v)}/{len(v)}")
    if agente:
        print(f"Agente: {len(agente.tiempos) - len(agente.rechazos)} de {len(agente.tiempos)} turnos contestados por el agente; "
              f"{len(agente.rechazos)} rechazados por las barandas; {sum(agente.tiempos) / max(1, len(agente.tiempos)):.1f} s en promedio")
        for m in agente.rechazos:
            print(f"   rechazo: {m}")
    total = [x for v in por_grupo.values() for x in v]
    print(f"TOTAL: {sum(total)}/{len(total)}")
    print(f"Preguntas abiertas (recomendar/combinar/definir): {abiertas_total}, bien {abiertas_ok}, "
          f"contestadas por el modelo {con_modelo_usado}")
    if respondedor:
        print(f"Respuestas del modelo con problemas de redacción (heurística): {con_calidad_mala} de {con_modelo_usado}")
        t = respondedor.tiempos
        print(f"Modelo: {sum(t) / max(len(t), 1):.1f} s en promedio, máximo {max(t, default=0):.1f} s; "
              f"rechazadas por las verificaciones: {len(respondedor.rechazos)} de {len(t)}")
        for x in respondedor.rechazos:
            print("   ", x)


if __name__ == "__main__":
    main()
