# Employment from exploration to publication

Run the [research project](../../../../econ-data/templates/research-project.json) from the ERS root. The example uses eight synthetic stores. Each store supplies full-time-equivalent employment before and after a wage increase. The statistic is the mean within-store change in New Jersey minus the mean within-store change in Pennsylvania, in full-time-equivalent employees per store.

```sh
pixi run --locked python harness/research.py --profile publication skills/econ-data/templates/research-project.json
```

1. `explore` loads `employment-v1.csv` and saves a two-row CSV, a Markdown table and `employment-change-v1`. `exploration-note` supplies the saved CSV and seminar theme to the drawing code. [The QMD](exploration.qmd) loads `summary.md` from its own generation. Keep the original input bytes, code and theme under Git. The runner stores their paths and SHA-256 in the completed stages.
2. [The adoption card](adoption.json) selects the trial producer, outcome unit and comparison. `current-result` replays the adopted calculation on its declared input. To publish the revision, replace `employment-v1.csv` with `employment-v2.csv` in `current-result.inputs` and its snapshot argument in `current-result.argv`. Rerun the same `publication` command with the same state store. The contrast changes from 2.00 to 2.50 FTE employees per store.
3. `seminar-source` sets the first result's keys into [the seminar QMD](seminar.qmd). `frozen-seminar` verifies [the dated release record](seminar-release.json) against the bound QMD, result, summary and projection theme. Inspect `frozen-seminar.outputs.html` for the released deck. Keep the generation path, release record, result, theme and PDF or HTML together. A later seminar takes a new date and a new release record.
4. `paper-source` fills [the current QMD](paper.qmd) from `current-result.statistics`. Its Markdown figure and table declare `fig-employment` and `tbl-employment`. Cite the source with `[@card1994minimum, p. 780, table 3]` and check the key in `references.bib`. `paper-html` runs Quarto. `paper-drawing` places the generated figure beside the compiled article. Inspect `paper-drawing.outputs.html` and retain the neighboring relative figure paths with the QMD and bibliography.

A palette revision goes in `paper-theme.json`. It reruns `paper-drawing` and reuses the bound QMD and compiled HTML. A revised input version reruns `current-result`, `paper-source`, `paper-html` and `paper-drawing`. Compare the signed contrast, the exhibit targets and the result and theme SHA-256 of the dated deck. Sources H §§25.1–25.5, 26.1–26.5, 29.5 and 33.5. [Quarto cross-references](https://quarto.org/docs/authoring/cross-references.html) and [Pandoc resource embedding](https://pandoc.org/MANUAL.html#option--embed-resources).

## TeX article and Beamer

Copy `employment-paper.tex` and `employment-beamer.tex` beside the published paper QMD, with `references.bib` and `figures/employment.pdf` at the same relative paths. Run `make build-paper PAPER=path/employment-paper.tex` and `make build-slides SLIDES=path/employment-beamer.tex`. The ERS builder runs LuaLaTeX, pBibTeX for the cited article, then two LuaLaTeX runs. The Beamer model uses `aspectratio=169`. Check the figure number, reference entry and page dimensions. Source E `docs/workflow/reporting_pipeline.md:93–147,173–209`, `draft/draft.tex:64–75` and `draft/slide.tex:1–5`, revision `6b3ea9b`.

## Marp presentation

Use this path when the project uses Marp. Copy [the Markdown deck](employment-marp.md) and the frozen generation's `employment.svg` to a release working directory. The front matter selects `marp: true`, the built-in `default` theme and 16:9 pages. Set the release project's dev dependency to `"@marp-team/marp-cli": "4.2.3"` and retain its `package-lock.json`. From the release directory, run the locked CLI with the release browser at the recorded path:

```sh
npm ci
npm exec -- marp --version
npm exec -- marp --browser-path "$MARPBROWSER" --allow-local-files --pdf employment-marp.md --output employment-marp.pdf
```

Record the input `employment-marp.md`, the frozen result and theme hashes, the browser version, the CLI version 4.2.3 and the output `employment-marp.pdf`. Use the local-file option on the release sources. In the PDF check the figure and appendix at projection width. Source E `slide/README.md:1–7`, `slide/weekly_iterations.md:1–13`, `package.json:24–27`, revision `6b3ea9b`. [Marp CLI options](https://github.com/marp-team/marp-cli#options).

## Touying presentation

Use [the Touying QMD](employment-touying.qmd) beside the frozen `employment.svg` in the presentation project. Install the [Quarto extension](https://github.com/kazuyanagimoto/quarto-touying-typst) at the project's selected Git revision via `quarto add kazuyanagimoto/quarto-touying-typst@REF`, with `REF` set to that revision. Retain the installed extension, Typst package versions and font names with the release. Run `quarto render employment-touying.qmd` and save `employment-touying.pdf`.

`#` opens a section and `##` opens a slide. Use `###` for a subheading within a slide. Put the state comparison in the main figure slide and move the weighting rule to the appendix after the extension's appendix shortcode. The deck sets 16:9 and uses 28 pt body text. Use a single plot per result slide. For a figure and a short definition on the same slide, size two columns to 60% and 40% and inspect the embedded axes at that width. Save the projection version of the plot from the frozen summary and theme. Inspect each PDF page at screen width for glyphs, the minimum text size, clipping, axis and legend text, line style and color. Compare the figure's sample, period and units with the saved summary, then record the PDF path, release ID and build command. Source H §§28.1–28.6. [Touying Quarto tutorial](https://kazuyanagimoto.com/quarto-touying-typst/tutorial.html).
