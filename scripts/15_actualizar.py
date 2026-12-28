"""Actualiza el catálogo y los datos de la tienda en una sola orden, y avisa qué cambió.

Corre los pasos 02 (descargar), 03 (documentos), 04 (fragmentos), 05 (índice) y 10 (datos de la tienda),
y compara los documentos de antes con los de ahora. Cerrar la web antes: bloquea la carpeta del índice.

Correr con:  uv run python scripts/15_actualizar.py
"""

import json
import subprocess
import sys
from pathlib import Path

from asistente_rag.novedades import cambios, raros

SCRIPTS = Path(__file__).resolve().parent
DOCUMENTOS = SCRIPTS.parent / "data" / "documentos.jsonl"
PASOS = ["02_descargar_catalogo.py", "03_construir_documentos.py", "04_fragmentar.py",
         "05_indexar.py", "10_datos_tienda.py"]


def leer() -> list[dict]:
    if not DOCUMENTOS.exists():
        return []
    return [json.loads(linea) for linea in DOCUMENTOS.read_text(encoding="utf-8").splitlines()]


def main() -> None:
    antes = leer()
    for paso in PASOS:
        print(f"- {paso}")
        r = subprocess.run([sys.executable, str(SCRIPTS / paso)], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"Falló {paso}:\n{r.stdout[-2000:]}{r.stderr[-4000:]}")
    despues = leer()
    print(f"\nProductos: {len(antes)} -> {len(despues)}")
    print("\n".join(cambios(antes, despues) or ["Sin cambios."]))
    avisos = raros(despues)
    if avisos:
        print("\nPara revisar en la tienda:")
        print("\n".join(avisos))


if __name__ == "__main__":
    main()
