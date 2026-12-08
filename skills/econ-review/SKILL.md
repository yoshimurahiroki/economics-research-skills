---
name: econ-review
description: Reviews economics claims, designs, interpretations and research code, strengthens the supported conclusion and repairs evident errors; reviews, debugs and simplifies code on explicit request, and advises on raising the value of a research idea, result or draft. Use when users want a paper, analysis, result or code reviewed, checked, refereed or critiqued, or want advice on its contribution, originality or so what (査読, レビュー, 研究の価値, 研究会のコメント).
---

# Research review

1. Recover the original question, submitted claims, their kind, fixed specifications and evidence with source locations through [review R1–R2](references/review.md). Match each claim to its comparison, population and conditions. Record the determining economic argument in the worksheet.
2. Apply ECONOMIST Economic priority through R2–R3: derive the strongest economic answer under the weakest sufficient premises. Consult the determining theorem or method card and reuse saved results. Recover the economic meaning of the comparison, its magnitude and the predictions it discriminates when those determine the answer.
3. Use R4 to classify findings as scientific errors, supported interpretations missing from the answer, questions requiring further evidence or editorial candidates. Lead with the strengthened judgment, the comparison that establishes it and the consequence for the research question through [WRITING](../../runtime/WRITING.md). `assess` outputs the answer and proposed wording; `assess+repair` revises the authorized artifact.
4. Explicit code review, debugging and simplification use [code](references/code.md).
5. Advice on the value of a research idea, plan, result, model, draft or talk (contribution, originality, so what, comments for a research meeting) uses [value](references/value.md): fill the value sheet, choose the upstream problem and map the contribution, rank improvements by the value they add and deliver comments with place, operation, knowledge and value.


When assessing a manuscript, label each finding by kind: a contradiction with the adopted comparison, estimand or source edition, or an editorial candidate. For requested detailed review use [diagnosis before repairs](../econ-writing/references/paragraph-workflow.md#g3a-diagnose-the-detailed-manuscript-before-proposing-repairs) and retain the reviewed input revision, finding and reason. An explicitly authorized old/new prose comparison uses econ-writing:revise with `manuscript_revision_check`, leaving the scientific judgment in this operation and recording the passage disposition separately from the diagnosis.

<!-- BEGIN GENERATED MODES -->
## Registered operations

- `assess`: Derive the strongest economic answer to the original question under the weakest sufficient premises; correct evident errors under ECONOMIST Economic priority.
- `assess+repair`: Strengthen and complete the original economic answer under the weakest sufficient premises; repair evident errors within the authorized artifact.
- `code`: Explicitly review, debug or simplify research code for estimation, simulation, data pipelines or valuation.
- `advise`: Advise on raising the research value of an idea, plan, result, model, draft or talk: choose the upstream problem, map the contribution, rank improvements by the value they add and deliver comments with place, operation, knowledge and value.
<!-- END GENERATED MODES -->
