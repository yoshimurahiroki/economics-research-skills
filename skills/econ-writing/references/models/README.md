# Typesetting scaffolds for slides and prose

These files are ERS-generated scaffolds: they show the typesetting, markers and quantity bindings of each format. They are no model of how to write. Structure, exhibits and wording come from published documents of the same kind, read through and kept open while writing ([Imitate exemplar documents](../../../../runtime/WRITING.md#imitate-exemplar-documents)).

Use the scaffold in the target language and format. The presentation, paper and policy models use Deshpande and Mueller-Smith (2022, *QJE*). The [quantity record](quantities.json) holds the bilingual storylines, source quantities, formulas, display bindings and twenty-four generated model templates. Edit those templates and the storyline’s `frame_messages`, then regenerate the model sources and traces.

```sh
pixi run --locked python harness/research_artifacts.py scalars --root . --spec skills/econ-writing/references/models/quantities.json --models
```

Choose the [English](../../../../profiles/top-five-en/PROFILE.md) or [Japanese](../../../../profiles/academic-ja/PROFILE.md) profile for wording and typesetting. Beamer uses `tex/slides/main.tex` and Quarto uses `tex/slides/pandoc_template.latex`.

Build a TeX deck with `make build-slides SLIDES=path` and a Quarto Beamer deck with `make slides-pdf QMD=path`. Give `.tex` and `.qmd` sources unique basenames because Quarto writes and deletes `<base>.tex`.

## What the scaffolds fix

The [genre registry](../../../../registry/genre_structures.json) supplies slot names and bindings. A model's `ers-structure` and slot markers tie its paragraphs to the storyline in the quantity record. Wording follows [WRITING](../../../../runtime/WRITING.md) and the profile.

Each body frame carries one message bound to the storyline. The scaffold's default title joins a role label and the message; the title the reader sees follows the exemplar decks. Set `title_kind` in a frame message to `question`, `figure_comparison` (with a registered exhibit) or `result` when the title itself conveys that message. A reading frame can cover related roles from the same reading group under one message. Parallel versions share the role sequence and the placement of headline quantities, and every numeral in a generated model is a bound quantity.

The prose scaffolds mark where bound quantities sit; the order and wording of the paragraphs come from the exemplar documents.

## Variations by use

| Use | English | Japanese | ERS route |
|---|---|---|---|
| Presentation (beamer, Quarto) | [slides-en.tex](slides-en.tex), [slides-en-qmd.qmd](slides-en-qmd.qmd) | [slides-ja.tex](slides-ja.tex), [slides-ja-qmd.qmd](slides-ja-qmd.qmd) | econ-writing slides, `make build-slides`, `make slides-pdf` |
| Three-slide talk | [slides3-en.tex](slides3-en.tex) | [slides3-ja.tex](slides3-ja.tex) | econ-writing, `short_talk` |
| Paper (Econometrica class) | [paper-en.tex](paper-en.tex) | [paper-ja.tex](paper-ja.tex) | econ-writing papers, `make build-paper PAPER=...`, [models.bib](models.bib) |
| Abstract and introduction | [prose-en.md](prose-en.md) | [prose-ja.md](prose-ja.md) | paper-workflow |
| Paper-reading notes (rubric 1–5) | [reading-en.md](reading-en.md) | [reading-exemplar-empirical-ja.md](reading-exemplar-empirical-ja.md) | econ-literature reading, econ-writing explanation |
| Paper-reading deck | [reading-slides-en.tex](reading-slides-en.tex) | [reading-slides-ja.tex](reading-slides-ja.tex), [reading-ja.md](reading-ja.md) | same rubric, beamer template |
| Theory-paper reading notes (rubric 1–5, theory type: model, driving assumptions, proof idea, theorems) | [reading-theory-en.md](reading-theory-en.md) | [reading-theory-ja.md](reading-theory-ja.md) | econ-literature reading, econ-writing explanation |
| Theory-paper reading deck | [reading-slides-theory-en.tex](reading-slides-theory-en.tex) | [reading-slides-theory-ja.tex](reading-slides-theory-ja.tex) | same, beamer template |
| Econometrics-paper reading notes (rubric 1–5, econometrics type: estimand, estimator, simulation, application and practice) | [reading-metrics-en.md](reading-metrics-en.md) | [reading-metrics-ja.md](reading-metrics-ja.md) | econ-literature reading, econ-writing explanation |
| Econometrics-paper reading deck | [reading-slides-metrics-en.tex](reading-slides-metrics-en.tex) | [reading-slides-metrics-ja.tex](reading-slides-metrics-ja.tex) | same, beamer template |
| Research meeting | [meeting-en.md](meeting-en.md) | [meeting-ja.md](meeting-ja.md) | `tex/slides/meeting_templates.json` `meeting`, `harness/research_meetings.py` |
| Policy memo | [memo-en.md](memo-en.md) | [memo-ja.md](memo-ja.md) | econ-writing, `memo` |
| Public column | [column-en.md](column-en.md) | [column-ja.md](column-ja.md) | general audience; Japanese uses 「、。」 |
| Figures and tables from saved results | | [figure-table examples](figure-tables/figure-table-examples.md) | paper and slide exhibits from the same coordinates |
| Research publication | [employment project](research-publication/workflow.md) | | Quarto paper, dated seminar, Marp, Touying and TeX |

Theory and econometrics notes and decks carry the claim layouts' bindings. The econometrics model redraws the proportions in Sigstad’s Table 2.

Japanese punctuation follows academic-ja: 「，．」 in papers, notes, memos and meeting material; 「、」 on slides; 「、。」 in public columns. Build a paper model with `make build-paper PAPER=path`.
