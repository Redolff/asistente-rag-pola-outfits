#!/usr/bin/env bash
# Corre todas las evaluaciones y los tests, en un resumen corto. Sin modelo (no necesita Ollama).
cd "$(dirname "$0")/.."
echo "tests: $(uv run pytest -q 2>&1 | tail -1)"
for f in preguntas preguntas_control preguntas_tanda2 preguntas_tanda3; do
  echo "$f: $(uv run python scripts/07_evaluar.py evaluaciones/$f.json 2>&1 | grep -E 'Acierto|decir que' | sed 's/Acierto entre los 4 primeros/acierto/;s/Sabe decir que no/no sé/' | tr '\n' ' ')"
done
for f in preguntas_producto preguntas_producto_tanda2 preguntas_conversacion; do
  echo "$f: $(uv run python scripts/11_evaluar_charlas.py evaluaciones/$f.json 2>&1 | grep -E '^Turnos')"
done
for f in "$@"; do
  echo "$f: $(uv run python scripts/13_evaluar_abiertas.py $f 2>&1 | grep -E '^TOTAL')"
done
