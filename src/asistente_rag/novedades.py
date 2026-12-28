"""Qué cambió entre dos fotos del catálogo y qué datos conviene mirar a mano."""

from statistics import median

from asistente_rag.documentos import formatear_precio


def _precio(d: dict) -> str:
    bajo, alto = d["precio_min"], d["precio_max"]
    return formatear_precio(bajo) if bajo == alto else f"{formatear_precio(bajo)} a {formatear_precio(alto)}"


def _combinaciones(d: dict) -> set[str]:
    return {" ".join(x for x in (v["color"], v["talle"]) if x) for v in d["variantes"]} - {""}


def cambios(antes: list[dict], despues: list[dict]) -> list[str]:
    """Una línea por novedad, comparando por id de producto."""
    viejos, nuevos = {d["id"]: d for d in antes}, {d["id"]: d for d in despues}
    lineas = [f"Nuevo: {d['nombre']} ({_precio(d)})" for i, d in nuevos.items() if i not in viejos]
    lineas += [f"Ya no está: {d['nombre']}" for i, d in viejos.items() if i not in nuevos]
    for i, d in nuevos.items():
        if i not in viejos:
            continue
        v = viejos[i]
        if (v["precio_min"], v["precio_max"]) != (d["precio_min"], d["precio_max"]):
            lineas.append(f"Precio: {d['nombre']}: {_precio(v)} -> {_precio(d)}")
        if v["disponible"] != d["disponible"]:
            lineas.append(f"Stock: {d['nombre']}: {'volvió a haber' if d['disponible'] else 'se agotó'}")
        elif _combinaciones(v) != _combinaciones(d):
            entraron = sorted(_combinaciones(d) - _combinaciones(v))
            salieron = sorted(_combinaciones(v) - _combinaciones(d))
            partes = [f"{t}: {', '.join(x)}" for t, x in (("entró", entraron), ("se agotó", salieron)) if x]
            lineas.append(f"Variantes: {d['nombre']}: {'; '.join(partes)}")
    return lineas


def raros(documentos: list[dict]) -> list[str]:
    """Datos que parecen mal cargados en la tienda (un precio diez veces fuera de lo normal, etc.)."""
    precios = [d["precio_min"] for d in documentos if d["precio_min"] > 0]
    medio = median(precios) if precios else 0
    lineas = []
    for d in documentos:
        if d["precio_min"] <= 0:
            lineas.append(f"Sin precio: {d['nombre']}")
        elif d["precio_min"] < medio / 10 or d["precio_max"] > medio * 10:
            lineas.append(f"Precio raro: {d['nombre']}: {_precio(d)}")
        if not d["descripcion"].strip():
            lineas.append(f"Sin descripción: {d['nombre']}")
    return lineas
