# asistente-rag

[Leer en español](README.md)

[![tests](https://github.com/Redolff/asistente-rag-pola-outfits/actions/workflows/tests.yml/badge.svg)](https://github.com/Redolff/asistente-rag-pola-outfits/actions/workflows/tests.yml)

A Python assistant that answers natural-language questions about the **public catalog** of a women's clothing store on Tienda Nube (Pola Outfits). The assistant and the store speak Spanish (Argentina), so the demo and the example questions below are in Spanish, with a gloss in English. Three rules:

1. **It shows where every answer comes from.** Each product comes with its photo, price and a link to the store.
2. **It says "I don't know"** when the catalog is not enough, and sends the customer to the store's WhatsApp.
3. **The language model cannot invent data.** Code picks the products, the model only writes the wording, and code checks what it wrote before showing it.

![Demo: recommendations, conversation memory, "I don't have that data" and products the store does not sell](docs/demo.gif)

> "¿Qué tenés para una boda de día?" (*what do you have for a daytime wedding?*) · "¿Hay camperas rojas en talle M?" (*red jackets in size M?*) · "¿Qué tela es?" (*what fabric is it?*) · "¿Perfumes vendés?" (*do you sell perfume?*) → *No tenemos ese producto en la tienda aún* (the store does not carry it).

**Result:** 92 % correct (54/59) on a fresh set of questions, with the criteria fixed before running and the full system including the model. Read [Honest results](#honest-results) before quoting that number: three exams with the author's questions scored 71 %, 68 % and 67 % on the first run.

**Stack:** Python 3.14 · Tienda Nube public API · `multilingual-e5-small` + local Qdrant · `qwen3:1.7b` served by Ollama (everything runs locally, no paid APIs) · 91 tests (run in CI) · custom evaluation sets.

A personal project for learning and for my portfolio. It uses the store's public catalog with the owner's permission. It uses no private data from the store or its customers.

## How it works

```
question ──► typo corrector ──► what kind of question is it? (code)
                                        │
        ┌───────────────┬───────────────┼────────────────────┬───────────────┐
        ▼               ▼               ▼                    ▼               ▼
   greeting / who   store info      about one product     open-ended         search with
   are you (code)   (code)          (fabric, measures)    (recommend,        filters
                    shipping,       quotes the product    combine, define)   + meaning
                    payment,        sheet or says              │
                    returns...      "I don't know"             ▼
                                                  real candidates (code)
                                                                │
                                                                ▼
                                                  local model writes (Qwen3 1.7B)
                                                                │
                                                                ▼
                                                  verification (code): only given
                                                  products? numbers from the sheet?
                                                  if it fails ► answer without the model
```

- **Download and cleaning:** the store's public API (no token) → 76 products → clean text (no HTML, no sustained ALL CAPS).
- **Chunking by section** (description, measurements, availability). The embedding model only reads 128 tokens, and 65 of the 70 product sheets in the first download were longer than that.
- **Hybrid search:** hard filters by rules (garment, color, size, price, material), then ranking by meaning with embeddings (`multilingual-e5-small`, local) stored in **Qdrant** (local mode, no server). The model and the index are swappable; MiniLM and NumPy are still available.
- **Conversation memory:** "¿y blanca?" (*and in white?*) or "¿en talle M?" (*in size M?*) inherit the garment from the previous question.
- **Local model** (`qwen3:1.7b` through Ollama) only on open-ended questions. It is optional: without it everything keeps working with answers built by code.

## What was measured and what was decided

Every decision was measured before it was made. The most useful findings:

| Decision | Measurement | Result |
|---|---|---|
| Understand the question with a model or with rules? | 61 cases | Rules: 48/49 correct. Model: 34/49. The model added filters nobody asked for. **Rules.** |
| Answer about fabric and measurements with a model or with rules? | 51 turns | Rules 51/51, model 47/51. The model **invented** a closure the product sheet never mentioned and misread a table cell (33 instead of 32). **Rules**, which copy the sentence from the sheet. |
| Does a similarity threshold work for "I don't know"? | A query for something the store does not sell ("running shoes") scored **higher** than valid queries. | **No.** The system needs to know what the store sells (catalog vocabulary) and an explicit list of what it does not. |
| Which embedding model? | Semantic search alone, no filters (21 cases) | MiniLM 12/21 (precision 20 %) against **e5-small 19/21 (precision 48 %)**. With the rules on top they nearly tie, because the rules do most of the work. **e5-small.** |
| NumPy or Qdrant? | All sets, same model | Identical results. Qdrant is used (a real vector database, same API as the server). |
| Where does the model help? | Open questions (wedding outfit, what goes with X, what "one size" means) | It writes naturally and understands paraphrases. It is used there, **with code verification**. |

### Honest results

The evaluation sets are in [`evaluaciones/`](evaluaciones/) (questions with automatic criteria). How to read the numbers: **a set that was used to tune the rules is no longer an exam**.

- **Clean exam** (21 questions written without seeing the rules, criteria fixed before running): **15/21 = 71 %** on the first run. Real failures: it could not say "no" to an unknown product ("perfume"), it did not understand "under 100,000", it missed the plural "suéteres", and "pantalón sastrero" (tailored trousers) was taken for a question about one product. They were fixed and that set is now spent.
- **Final set, not tuned** (59 questions, full system with the model, criteria fixed beforehand): **54/59 = 92 %**. The 4 real failures were fixed.
- **Second clean exam** (22 turns from 19 conversations, questions written by the author without seeing the rules, criteria committed before running): **15/22 = 68 %** on the first run. Real failures: "boots or sneakers?" did not show the boots, "for Christmas" switched off the garment filter, a verb ("ir a trabajar", *to go to work*) was taken for an unknown product, the model recommended a jacket for summer, and "is the WhatsApp a bot or the owner?" was answered as if the question were about the assistant. They were fixed and that set is spent (one criterion of mine was wrong and was corrected separately).
- **Third exam** (18 questions in a single conversation, written by the author, who had already used the web page; criteria committed before running): **12/18 = 67 %**, the same with and without the model (no question reached it). Failures: "what kind of clothes do you have?" shows products instead of the categories, "long sleeve" and "fitted" T-shirts are not understood, "party accessories" offers dresses, "hoodies or jackets" shows only jackets, and "the most expensive clothes" includes a handbag. They were fixed (18/18) and that set is now spent.
- **Limitation:** the 59 questions were written by the developer, assisted by Claude, who knew the system. So the 92 % is a ceiling, not a floor: the exams with criteria fixed beforehand and the author's questions scored 71 %, 68 % and 67 % before fixes. An exam from people who have not seen the project is still missing.

How the work was done: questions and criteria committed **before** running, one run, failure analysis, fixes, and a re-run of **all** evaluation sets to catch regressions.

### Agent with tools (experiment)

Besides the rules-based flow there is an **agent** (`src/asistente_rag/agente.py`): the local model picks among 6 read-only tools (`buscar_productos`, `sugerir`, `ver_ficha`, `ver_medidas`, `datos_tienda`, `derivar_whatsapp`) and decides how many times to call them. The same guardrails check its final answer and, if they fail, code answers instead. To try it in the web page: `bash scripts/iniciar.sh --agente`.

It was measured on the same sets, with no new rules written for it, using `qwen3:1.7b` on CPU:

| Set | Agent, 1st run | Agent, after fixing my tools | Rules, before tuning | Rules, tuned |
|---|---|---|---|---|
| Exam 2 (22 turns) | 16 | 17 | 15 | 22 |
| Clean exam 1 (21) | 16 | 14 | 15 | 20 |
| Final set (59) | 41 | 45 | 54 | 57 |

Honest reading: the agent performs **about like the untuned rules** on the small sets and worse on the big one, takes ~6 s per question (the rules take 0 s), and its mistakes are varied. It answers "thanks for your purchase", says "we have no boots", asks for details instead of showing what the tool returned, or picks the wrong tool when there are many. Part of the failures come from the criteria (for example, requiring the phrase "No tenemos" when "We don't sell perfume" is also correct). The guardrails rejected 5 to 25 % of its answers; without them the agent would have invented names and numbers. What worked best was **giving it tools that do the delicate part in code** (`ver_medidas` reads the measurement table with code: when the model read it alone it picked the wrong column). I also tried `qwen3:4b` (2.5 GB): on this CPU it takes ~55 s per call because it spends its tokens reasoning in plain text and never reaches a tool call (0 of 102 turns answered by the agent; the guardrails rejected every answer and the rules answered). I uninstalled it. Trying it properly needs a GPU or a model served by an API, which is outside what can be done without spending money.

### Known limits

- The code verifies names, numbers and concrete attributes (material, print, closure…), but **not style adjectives** ("ideal for a formal look") nor which color *each* recommended product comes in: once the model said "both available in black" and one was burgundy.
- The local model takes about 10 s per open-ended question on CPU.
- If a product sheet does not mention a material, "is it linen?" answers "I don't have that data", not "no".
- The catalog is a snapshot (76 products, updated 23/12/2026); the store keeps changing.

## What I learned

- **A small model does not replace code where the data is exact.** `qwen3:1.7b` did worse than the rules at understanding the question (34/49 against 48/49) and at answering about measurements and fabrics (it invented a closure the sheet did not have and read the neighboring column of a table). Where it helped was writing recommendations, with code choosing the products and checking the text.
- **Checking what the model writes is half the work.** The guardrails (product names, numbers, attributes such as material or print) discarded between 5 and 25 % of the agent's answers. What code cannot check, such as a style adjective, remains a limit.
- **"I don't know" does not come from a similarity threshold.** Search by meaning always returns something, and "running shoes" scored higher than valid queries. It took a list of what the store sells and what it does not.
- **An evaluation number is worth as much as its test set.** Tuning rules against the same questions reaches 84-100 %; with new questions the score was 71 % and 68 %. That is why criteria are fixed before running and a set used for fixes is marked as spent.
- **More tools did not make the agent better.** With 6 tools the 1.7B model chose worse, and changing one sentence in the prompt made it answer without using them. Every prompt change gets measured.
- **The costliest bugs were mine, not the model's, and the evaluation found them.** A size stored in lowercase nullified every size search from the agent, a web example answered "we don't have it" when the garment existed in other sizes, and an empty group in a regular expression took down a whole set.
- **Local is enough to learn, not for everything.** On CPU a written answer takes about 10 s, and a 4B model never got to call tools (see the agent experiment).

## How to run it

Requirements: Linux/macOS, [`uv`](https://docs.astral.sh/uv/). Torch is installed **CPU-only** (no GPU needed).

```bash
uv sync                                          # install dependencies (Python 3.14)

# 1) Build the data (stored in data/, which is not versioned)
uv run python scripts/02_descargar_catalogo.py   # the store's public catalog
uv run python scripts/03_construir_documentos.py
uv run python scripts/04_fragmentar.py
uv run python scripts/05_indexar.py              # downloads e5-small (~470 MB) and builds the local Qdrant index
uv run python scripts/10_datos_tienda.py         # shipping, payment, returns (from the public pages)
# to refresh later, all steps at once, with a report of what changed:
uv run python scripts/15_actualizar.py

# 2) Try it
bash scripts/iniciar.sh                          # local web page at http://127.0.0.1:8000
uv run python scripts/08_responder.py "algo para una boda"   # from the terminal, no model
```

With the local model for open-ended questions (optional): install [Ollama](https://ollama.com), pull the model with `ollama pull qwen3:1.7b`, keep it running (`ollama serve`) and use `bash scripts/iniciar.sh --modelo`. The tool-calling agent is tried with `--agente`.

### Tests and evaluations

```bash
uv run pytest                                    # tests (CI skips 3 that need the local catalog)
bash scripts/14_todo.sh                          # tests + all evaluation sets
uv run python scripts/07_evaluar.py evaluaciones/examen_limpio.json
```

## Structure

```
src/asistente_rag/   filtros, buscador, productos (fabric/measures), tienda, abiertas,
                     respuesta_modelo (+ verification), agente, conversacion,
                     ortografia, vocabulario, embeddings, indice (NumPy and Qdrant)
scripts/             numbered steps: download → documents → chunks → index → web
evaluaciones/        questions with criteria, one file per set
tests/               unit tests
web/                 local interface
docs/                demo.gif
```

Module and script names are in Spanish, like the product and the store.

## Data and privacy

**License:** the code is MIT. The Pola Outfits logo and its product photos (shown in the demo) belong to the store, are used with the owner's permission and are **not** covered by that license.

Only what any shopper sees on the public store is used. The store's phone number, address and email are read from its website at run time and saved in `data/` (outside git). There are no keys in the repository.

## Next steps

- An exam written by people who have not seen the project, to get a number without bias.
- Try the agent with a larger model (needs a GPU or an API).
- Compare with embeddings from a paid API, a Qdrant server or pgvector.
- Verify style adjectives and the color of each recommended product.
- Automate the catalog refresh.

## Author

Federico Redolfo. Portfolio project aimed at AI Engineer roles.
