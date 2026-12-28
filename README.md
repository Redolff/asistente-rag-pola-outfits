# asistente-rag

[Read in English](README.en.md)

[![tests](https://github.com/Redolff/asistente-rag-pola-outfits/actions/workflows/tests.yml/badge.svg)](https://github.com/Redolff/asistente-rag-pola-outfits/actions/workflows/tests.yml)

Asistente en Python que responde consultas en lenguaje natural sobre el **catálogo público** de una tienda de ropa de mujer en Tienda Nube (Pola Outfits), con tres reglas:

1. **Muestra de dónde sale cada respuesta**: cada producto viene con su foto, precio y enlace a la tienda.
2. **Dice que no sabe** cuando el catálogo no alcanza (y deriva al WhatsApp de la tienda).
3. **El modelo de lenguaje no puede inventar datos**: el código elige los productos, el modelo solo redacta, y el código verifica lo que escribió antes de mostrarlo.

![Demo del asistente: recomendaciones, memoria de la charla, "no tengo ese dato" y productos que no se venden](docs/demo.gif)

> "¿Qué tenés para una boda de día?" · "¿Hay camperas rojas en talle M?" · "¿Qué tela es?" · "¿Perfumes vendés?" → *No tenemos ese producto en la tienda aún.*

**Resultado:** 92 % de acierto (54/59) en una tanda de preguntas nueva, con criterios fijados antes de correr y el sistema completo con modelo (ver [Resultados honestos](#resultados-honestos)).

**Stack:** Python 3.14 · API pública de Tienda Nube · `multilingual-e5-small` + Qdrant local · `qwen3:1.7b` con Ollama (todo local, sin APIs de pago) · 91 tests (en el CI) · evaluaciones propias.

Proyecto propio, de portfolio y aprendizaje. Usa el catálogo público de la tienda con permiso de su dueña. No usa ningún dato privado de la tienda ni de sus clientas.

## Cómo funciona

```
pregunta ──► corrector de tipeos ──► ¿qué tipo de pregunta es? (código)
                                        │
        ┌───────────────┬───────────────┼────────────────────┬───────────────┐
        ▼               ▼               ▼                    ▼               ▼
   saludo / quién   datos de la     sobre un producto     abierta            búsqueda
   sos (código)     tienda (código)  (tela, medidas)      (recomendar,       con filtros
                    envíos, pagos,   cita la ficha        combinar, definir)  + significado
                    cambios...       o dice "no sé"             │
                                                                ▼
                                                  candidatos reales (código)
                                                                │
                                                                ▼
                                                  modelo local redacta (Qwen3 1.7B)
                                                                │
                                                                ▼
                                                  verificación (código): ¿nombra solo
                                                  productos dados? ¿números de la ficha?
                                                  si falla ► respuesta sin modelo
```

- **Descarga y limpieza:** la API pública de Tienda Nube (sin token) → 76 productos → texto limpio (sin HTML ni MAYÚSCULAS sostenidas).
- **Fragmentado por secciones** (descripción, medidas, disponibilidad), porque el modelo de embeddings solo lee 128 tokens y 65 de 70 fichas (en la primera descarga) lo superaban.
- **Búsqueda híbrida:** filtros duros por reglas (prenda, color, talle, precio, material) y después orden por significado con embeddings (`multilingual-e5-small`, local) guardados en **Qdrant** (modo local, sin servidor). El modelo y el índice son intercambiables (MiniLM y NumPy siguen disponibles).
- **Memoria de la conversación:** "¿y blanca?" o "¿en talle M?" heredan la prenda de la pregunta anterior.
- **Modelo local** (`qwen3:1.7b` con Ollama) solo en las preguntas abiertas. Es opcional: sin él, todo sigue funcionando con respuestas armadas por código.

## Qué se midió y qué se decidió

Se midió cada decisión antes de tomarla. Lo más útil de lo aprendido:

| Decisión | Medición | Resultado |
|---|---|---|
| ¿Entender la pregunta con un modelo o con reglas? | 61 casos | Reglas: 48/49 aciertos. Modelo: 34/49. El modelo agregaba filtros que nadie pidió. **Reglas.** |
| ¿Contestar sobre tela y medidas con modelo o con reglas? | 51 turnos | Reglas 51/51, modelo 47/51. El modelo **inventó** un cierre que la ficha no mencionaba y leyó mal una celda de la tabla (33 en vez de 32). **Reglas** (copian la frase de la ficha). |
| ¿Sirve un umbral de similitud para decir "no sé"? | Una consulta que no se vende ("zapatillas para correr") puntuó **más** que consultas válidas. | **No.** Hace falta saber qué se vende (vocabulario del catálogo) y una lista de lo que no. |
| ¿Qué modelo de embeddings? | Búsqueda semántica sola, sin filtros (21 casos) | MiniLM 12/21 (precisión 20 %) contra **e5-small 19/21 (precisión 48 %)**. Con las reglas encima casi empatan, porque ellas hacen la mayor parte del trabajo. **e5-small.** |
| ¿NumPy o Qdrant? | Todas las tandas con el mismo modelo | Resultados idénticos. Se usa Qdrant (base vectorial real, misma API que el servidor). |
| ¿Dónde sí aporta el modelo? | Preguntas abiertas (boda, qué combina, qué es "talle único") | Redacta natural y entiende paráfrasis. Entra ahí, **con verificación por código**. |

### Resultados honestos

Las evaluaciones están en [`evaluaciones/`](evaluaciones/) (preguntas con criterios automáticos). Ojo con cómo leer los números: **una tanda que se usó para ajustar reglas ya no es un examen**.

- **Examen limpio** (21 preguntas escritas sin ver las reglas, criterios fijados antes de correr): **15/21 = 71 %** la primera vez. Los fallos reales: no sabía decir que no a un producto desconocido ("perfumes"), "menor a 100.000", el plural "suéteres", "pantalón sastrero" se tomaba por una pregunta de producto. Se corrigieron y esa tanda quedó gastada.
- **Tanda final sin ajustar** (59 preguntas, sistema completo con modelo, criterios fijados antes): **54/59 = 92 %**. Se corrigieron los 4 fallos reales.
- **Segundo examen limpio** (22 turnos de 19 charlas, preguntas del autor escritas sin ver las reglas, criterios commiteados antes de correr): **15/22 = 68 %** a la primera. Fallos reales: "¿botas o zapatillas?" no mostraba las botas, "para la Navidad" apagaba el filtro de prenda, un verbo ("ir a trabajar") se tomaba por un producto desconocido, el modelo recomendó una campera para el verano, y "¿el WhatsApp es un bot o la dueña?" se contestó como si preguntaran por el asistente. Se corrigieron y esa tanda quedó gastada (un criterio mío estaba mal escrito y se corrigió aparte).
- **Tercer examen** (18 preguntas seguidas en una sola charla, escritas por el autor, que ya había usado la web; criterios commiteados antes de correr): **12/18 = 67 %**, igual con y sin modelo (ninguna llegó al modelo). Fallos: "¿qué tipo de ropa tenés?" muestra productos en vez de las categorías, "remeras manga larga" y "ajustadas" no se entienden, "accesorios para fiesta" ofrece vestidos, "buzos o camperas" muestra solo camperas y "la ropa más cara" incluye una cartera. Se corrigieron (18/18) y esa tanda quedó gastada.
- **Limitación:** esas 59 preguntas las escribió el desarrollador asistido por Claude conociendo el sistema, así que el 92 % es el techo, no el piso: los exámenes con criterios fijados antes y preguntas del autor dieron 71 %, 68 % y 67 % antes de corregir. Falta un examen de personas que no hayan visto el proyecto.

Cómo se trabajó: preguntas y criterios commiteados **antes** de correr, una corrida, análisis de fallos, corrección y re-corrida de **todas** las evaluaciones para detectar regresiones.

### Agente con herramientas (experimento)

Además del flujo por reglas hay un **agente** (`src/asistente_rag/agente.py`): el modelo local elige entre 6 herramientas de solo lectura (`buscar_productos`, `sugerir`, `ver_ficha`, `ver_medidas`, `datos_tienda`, `derivar_whatsapp`) y decide cuántas veces llamarlas. Las mismas barandas verifican su respuesta final y, si falla, contesta el código. Probarlo en la web: `bash scripts/iniciar.sh --agente`.

Se midió con las mismas tandas, sin reglas nuevas para él, con `qwen3:1.7b` en CPU:

| Tanda | Agente, 1.ª corrida | Agente, tras corregir mis herramientas | Reglas, antes de ajustarlas | Reglas, ajustadas |
|---|---|---|---|---|
| Examen 2 (22 turnos) | 16 | 17 | 15 | 22 |
| Examen limpio 1 (21) | 16 | 14 | 15 | 20 |
| Tanda final (59) | 41 | 45 | 54 | 57 |

Lectura honesta: el agente rinde **parecido a las reglas sin ajustar** en las tandas chicas y peor en la grande, tarda ~6 s por pregunta (las reglas, 0 s) y sus errores son variados: contesta "gracias por tu compra", dice "no tengo botas", pregunta detalles en vez de mostrar lo que la herramienta devolvió o elige mal la herramienta cuando hay muchas. Parte de los fallos son del criterio (por ejemplo, exigir la frase "No tenemos" cuando "No vendemos perfumes" también es correcto). Las barandas rechazaron entre el 5 y el 25 % de las respuestas; sin ellas el agente habría inventado nombres y números. Lo que mejor funcionó fue **darle herramientas que hacen lo delicado por él** (`ver_medidas` lee la tabla con código: cuando el modelo la leía solo se equivocaba de columna). Probé también `qwen3:4b` (2,5 GB): en esta CPU tarda ~55 s por llamada porque gasta los tokens razonando en texto y nunca llega a llamar a una herramienta (0 de 102 turnos contestados por el agente; las barandas lo rechazaron siempre y contestaron las reglas). Lo desinstalé. Probarlo bien pide GPU o un modelo servido por API, fuera de lo que se puede hacer sin gastar.

### Límites conocidos

- El código verifica nombres, números y características concretas (material, estampado, cierre…), pero **no los adjetivos de estilo** ("ideal para un look formal") ni qué color tiene *cada* producto recomendado: una vez el modelo dijo "ambas disponibles en negro" y una era bordó.
- El modelo local tarda unos 10 s por pregunta abierta en CPU.
- Si la ficha no menciona un material, "¿es de lino?" responde "no tengo ese dato", no "no".
- El catálogo es una foto (76 productos, actualizado el 23/12/2026); la tienda cambia.

## Qué aprendí

- **Un modelo chico no reemplaza al código donde hay datos exactos.** `qwen3:1.7b` midió peor que las reglas para entender la pregunta (34/49 contra 48/49) y para contestar sobre medidas y telas (inventó un cierre que la ficha no tenía y leyó la columna de al lado en una tabla). Donde sí sirvió fue redactando recomendaciones, con el código eligiendo los productos y revisando el texto.
- **Verificar lo que escribe el modelo es la mitad del trabajo.** Las barandas (nombres de productos, números, características como material o estampado) descartaron entre el 5 y el 25 % de las respuestas del agente. Lo que el código no puede comprobar, como un adjetivo de estilo, sigue siendo un límite.
- **"No sé" no sale de un umbral de similitud.** La búsqueda por significado siempre devuelve algo, y "zapatillas para correr" puntuó más alto que consultas válidas. Hizo falta una lista de lo que se vende y de lo que no.
- **Un número de evaluación vale lo que vale la tanda.** Ajustando reglas contra las mismas preguntas se llega al 84-100 %; con preguntas nuevas dio 71 % y 68 %. Por eso los criterios se fijan antes de correr y una tanda usada para corregir queda marcada como gastada.
- **Más herramientas no mejoraron al agente.** Con 6 herramientas el modelo de 1,7B elegía peor, y cambiar una frase del prompt hizo que contestara sin usarlas. Todo cambio de prompt se mide.
- **Los errores más caros fueron míos, no del modelo, y los encontró la evaluación.** Un talle guardado en minúsculas anulaba toda búsqueda por talle del agente, un ejemplo de la web contestaba "no tenemos" cuando la prenda existía en otros talles, y un grupo vacío en una expresión regular tiró una tanda entera.
- **Lo local alcanza para aprender, no para todo.** En CPU una respuesta redactada tarda unos 10 s, y un modelo de 4B no llegó a llamar herramientas (ver el experimento del agente).

## Cómo correrlo

Requisitos: Linux/macOS, [`uv`](https://docs.astral.sh/uv/). Torch se instala **solo CPU** (no hace falta GPU).

```bash
uv sync                                          # instala dependencias (Python 3.14)

# 1) Construir los datos (se guardan en data/, que no se versiona)
uv run python scripts/02_descargar_catalogo.py   # catálogo público de la tienda
uv run python scripts/03_construir_documentos.py
uv run python scripts/04_fragmentar.py
uv run python scripts/05_indexar.py              # baja e5-small (~470 MB) y arma el índice en Qdrant local
uv run python scripts/10_datos_tienda.py         # envíos, pagos, cambios (de las páginas públicas)
# para actualizar después, todo junto y con aviso de qué cambió:
uv run python scripts/15_actualizar.py

# 2) Probar
bash scripts/iniciar.sh                          # web local en http://127.0.0.1:8000
uv run python scripts/08_responder.py "algo para una boda"   # desde la terminal, sin modelo
```

Con el modelo local para las preguntas abiertas (opcional): instalar [Ollama](https://ollama.com), bajar el modelo con `ollama pull qwen3:1.7b`, dejarlo corriendo (`ollama serve`) y usar `bash scripts/iniciar.sh --modelo`. El agente con herramientas se prueba con `--agente`.

### Tests y evaluaciones

```bash
uv run pytest                                    # tests (en el CI se saltean 3 que usan el catálogo local)
bash scripts/14_todo.sh                          # tests + todas las evaluaciones
uv run python scripts/07_evaluar.py evaluaciones/examen_limpio.json
```

## Estructura

```
src/asistente_rag/   filtros, buscador, productos (tela/medidas), tienda, abiertas,
                     respuesta_modelo (+ verificación), agente, conversacion,
                     ortografia, vocabulario, embeddings, indice (NumPy y Qdrant)
scripts/             pasos numerados: descargar → documentos → fragmentos → índice → web
evaluaciones/        preguntas con criterios, por tanda
tests/               pruebas unitarias
web/                 interfaz local
docs/                demo.gif
```

## Datos y privacidad

**Licencia:** el código es MIT. El logo de Pola Outfits y las fotos de sus productos (que aparecen en la demo) son de la tienda, se usan con permiso de su dueña y **no** están cubiertos por esa licencia.

Solo se usa lo que ve cualquier compradora en la tienda pública. Teléfono, dirección y mail de la tienda se leen de su web en tiempo de ejecución y se guardan en `data/` (fuera de git). No hay claves en el repo.

## Pendientes

- Un examen con preguntas de personas que no hayan visto el proyecto, para tener un número sin sesgo.
- Probar el agente con un modelo más grande (necesita GPU o una API).
- Comparar con embeddings de una API de pago, un servidor Qdrant o pgvector.
- Verificar adjetivos de estilo y el color de cada producto recomendado.

## Autor

Federico Redolfo — proyecto de portfolio hacia puestos de AI Engineer.
