# Update the employment figure palette for Issue #42

## Classification

Routine. The [publication DAG](../../econ-data/templates/research-project.json) draws the figure from archived inputs. Use `harness/check_research_smoke.py` to verify regeneration. For exploratory tasks, save the decision and what to verify in the [exploration record](exploration-record.md).

Find the assignment by its work-plan ID and reuse its saved card. For a new card, save it as `work/<assignment-id>-card.md` or at the requested path. Copy the adopted specification and input versions, execution directory, result ID and acceptance condition from the assignment into the fields below. Record the owner, due date and parent issue with the assignment ID.

For a new estimate, use the same fields. The following entries show how to specify the estimate before running an assigned analysis.

| Field | New estimate example |
|---|---|
| Inputs | A-016, parent E3. Use the adopted `regional-empirical-v1` specification and the assigned hashes for the input panel and `pixi.lock`. |
| Outputs | Save `empirical-compute.outputs.fit` and use `empirical-figures.outputs.workforce-bins-pdf` to show the wage comparison. |
| Adopted result | Produce `regional-empirical-analysis` for the assigned 2024 district-month sample. |
| Acceptance condition | The estimation command exits 0. The saved estimate matches the adopted estimand, specification and sample, and meets the estimator-specific acceptance conditions in econ-data/references/workflow.md X4. Attach the result ID and needed termination or residual diagnostics. The figure uses the saved coordinates. |
| Regeneration command | Run from the project root with `pixi run --locked python harness/research.py --root . --profile empirical-analysis skills/econ-data/templates/research-project.json`. Put the exact command in a fenced block. |

Run `pixi run --locked python harness/research_task.py CARD.md` before handoff. Send the checked card with its result ID and acceptance condition.

## Inputs

- [Publication DAG](../../econ-data/templates/research-project.json), profile `publication`, and its `paper-drawing` stage.
- The `current-result` summary table and `paper-html` bundle from the same manifest, with their selected generation paths and SHA-256 values. Keep the recorded `employment-v1.csv` input snapshot.
- `paper-theme.json`. Set the New Jersey series to `#007256` and retain the Pennsylvania category and legend order.

## Outputs

- `paper-drawing.outputs.figure` and `paper-drawing.outputs.figure-pdf` for `fig-employment`.
- `paper-drawing.outputs.html` and its adjacent `figures/employment.svg` for the article. Report the generation paths listed by the runner.

## Adopted result

[Employment adoption](../../econ-writing/references/models/research-publication/adoption.json) selects `employment-change-v1`. The sample is eight stores observed before and after the wage increase. The New Jersey minus Pennsylvania mean change is +2.00 full-time-equivalent employees per store.

## Acceptance condition

After the palette edit and a successful run, `paper-drawing` reports `executed` and `current-result` and `paper-html` report `reused`. The HTML opens the adjacent SVG, both figure formats show the New Jersey series in the selected color, and Table 1 and Figure 1 use the same saved state means. Report the exit status, the output paths and the adopted result ID in the Issue.

## Regeneration command

Run from the ERS root.

```sh
pixi run --locked python harness/research.py --profile publication skills/econ-data/templates/research-project.json
```

Sources H §§32.1–32.4. E `docs/workflow/ai_coding.md:118–147`, revision `6b3ea9b`.

For curated materials, cite adopted decisions as `[D-012]` and adopted results as `[R-007]`.
Display a saved value with its unit as `[R-007] {2.00 FTE employees per store}`.
Display a decision's saved wording as `[D-012] {Use the common sample}`.
