# Run research outputs

1. Run the Make target that produces the requested result. Use `make check` for an ERS-wide check. For a project with a Pixi task or script as its entry point, run it with `pixi run --locked`.
2. Save generated artifacts in the project's output folders.
3. For a failed Make target, use its diagnostic to locate the failing recipe. Consult the locked Pixi command, the environment or the relevant configuration at that step. Repair an evident local error and rerun once.
4. Report the produced numbers and file paths answering the question.

For independent replication from a masked manuscript, use the [handoff and comparison](reproducible-workflow.md#hand-off-a-masked-manuscript-for-independent-replication). Record [the command and environment](reproducible-workflow.md#record-the-command-and-restore-its-environment). For an execution discrepancy, [reduce the first divergent stage](reproducible-workflow.md#reduce-a-reproduction-error-to-its-first-divergent-stage).

Render TeX papers with `make build-paper PAPER=path` and TeX slides with `make build-slides SLIDES=path`. For Quarto, use `make quarto-html QMD=path`, `make quarto-pdf QMD=path`, `make slides-pdf QMD=path` for Beamer or `make quarto-reveal QMD=path` for Reveal.js. Give TeX and Quarto sources distinct basenames.
