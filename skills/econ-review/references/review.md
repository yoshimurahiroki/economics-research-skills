# Review procedure

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-review/references/review.md SECTION` (its number or title).

- R1. Target
- R2. Rebuild the economist's chain
- R3. Checks by kind of claim
  - Exploration criteria
- R4. Findings
  - Versioned sentence review
- R5. Versions, independence and decisions
  - Independent, blinded and comparative assessment
- R6. Delivery
<!-- END GENERATED CONTENTS -->

Review follows ECONOMIST [Economic priority](../../../runtime/ECONOMIST.md#economic-priority) and Requested work for the premises, the conclusion and the order of findings and further work. This procedure adds the claim-by-claim check, the finding record and the delivery of a review. Preserve the user's question, fixed specifications and actual evidence; reuse saved work in the existing worksheet.

## R1. Target

Record the artifact/version, original research question, actual submitted claims and requested use, with their locations or user source tags. Criticism addresses a concrete assertion or proposed operation from that material; assistant-selected implementations are proposals to explain directly. Classify each claim as a description or coefficient, causal effect, prediction, theoretical result, recommendation, numerical or implementation result, or presentation, and reconstruct the comparison, target, relevant conditions and evidence of each consequential claim. A factually correct sentence can give the reader the wrong answer when it omits a comparison, supported economic implication or competing explanation that changes the judgment. `assess` delivers the judgment; `assess+repair` also changes the authorized artifact.

## R2. Rebuild the economist's chain

Recover the [economist's chain](../../../runtime/ECONOMIST.md): question → target → supporting result → case evidence → conclusion. Derive the strongest answer under Economic priority in one pass:

1. Retrieve the theorem, method card or saved calculation that carries the central conclusion and the decisive derivation for the original question. Reconstruct the observations or choices, common outcome, units, population and period of the comparison; for a quantitative interpretation use a baseline, range or decision threshold from the adopted evidence.
2. Compare the result with the predictions at stage 3. Name the behavior or constraint that determines it. Where competing explanations predict the same observation, identify the shared predictions and the observations where they diverge, and record which explanations the saved evidence supports, contradicts or leaves observationally equivalent. A descriptive summary or a fixed model deduction establishes the requested comparison or implication from its own evidence or premises.
3. Establish each gain by a determining theorem, source or calculation: the additional economic settings where the conclusion holds, or a stronger concrete statement from the adopted premises. A classification of institutions serves the claim when its assignment rule matches the change that defines the estimand; compare a consequential competing classification with that rule before choosing.
4. Record the strengthened answer and its derivation in Result against the predictions, Magnitude and Decision of the [worksheet](../../../runtime/WORKSHEET.md#6-interpretation-and-decision), with source tags, the conditions that change the substantive conclusion and the implication for behavior, mechanism, efficiency or institutional choice.

Explicit model premises support their derived model conclusions; factual claims use case evidence. A new premise is an explicit change in the derivation. Requested targets and specifications determine the interpretation being strengthened.

## R3. Checks by kind of claim

Select the applicable row and determining reference. Inspect saved evidence first and derive the requested result from it under ECONOMIST Requested work.

| Claim | Determining check |
|---|---|
| Description or coefficient | Derive the information established by the requested statistic, specification, sample, units and covariance. Use comparable levels, rates, denominators or contributions to explain the size and meaning of the difference. For a selected sample, establish the population the statistic describes; for a wider claim retrieve the adopted result for that population. Causal claims use their identifying result. |
| Causal effect | Match the submitted claim's target and population to the saved specification and the observed assignment. Use the applicable card below to derive the strongest substantive conclusion the design supports. Derive any failure from a source-backed contradiction of the identifying restriction. State the economic gain from any relaxation. Attach identifying conditions, weights or measurement mappings to the substantive conclusion when they determine its meaning. When precision changes the answer, relate the adopted interval or sensitivity result to the economic magnitude it rules out or admits under its own conditions. A requested estimate uses the [empirical procedure](../../econ-data/references/empirical.md) within Requested work. |
| Prediction | Match the target, available information, evaluation population and reported loss to the saved evaluation. Compare predictions for the same outcomes and state which comparison discriminates competing explanations when mechanism is the research question. |
| Theory or recommendation | Map the domain, hypotheses, feasible choices and objective to the proof or solved response. Derive the adopted choice and its economic consequences with the weakest sufficient hypotheses. For choice requests, follow ECONOMIST Selecting an action: derive contrasting problem settings, their responses and different preferred actions, then choose one concrete action. Public premises select that economic setting or establish a consequential result. |
| Structural or numerical result | Match parameters, moments, normalizations and code to the [adopted model](../../econ-design/references/designs.md#structural-estimation-and-counterfactuals). Inspect original equilibrium, feasibility or deviation residuals at the saved solution. Carry counterfactual changes through affected choices using consistent welfare accounting. |
| Numbers and sources | Trace decisive quantities to their sample, unit, period and saved result. Match the conclusion about size or precision to the actual cited quantities and conditions; recompute derived differences or ratios with their comparable baseline. Preserve the result across small rounding and presentation differences. For a registered evidence contract, `harness/research_evidence.py review` supplies selected original passages and bindings. |
| Code or pipeline | Trace the implicated producer and consumers, keys, joins, weights, sample and formula through the [implementation rules](../../econ-data/references/implementation.md). |
| Writing or exhibits | Recover what the reader learns from each result and how it bears on the original question. Preserve the established claim, its determining comparison and any condition changing its meaning while applying [WRITING](../../../runtime/WRITING.md). Inspect changed rendered pages for a requested visual artifact using the [rendering procedure](../../econ-writing/references/artifact-writing.md). |

An explicitly requested diagnostic is interpreted against its own null and target.

Choose the causal method from the assignment recorded in the source.

- For random assignment, use [experiments](../../econ-design/references/causal-models/rd-iv-experiments.md#experiments). For assignment at a known threshold, use [regression discontinuity](../../econ-design/references/causal-models/rd-iv-experiments.md#regression-discontinuity).
- For a common policy date with treated and comparison groups, use [difference-in-differences](../../econ-design/references/causal-models/did.md).
- For staggered policy timing, use [staggered adoption](../../econ-design/references/causal-models/did.md#staggered-adoption). For an instrument that changes treatment, use [instrumental variables](../../econ-design/references/causal-models/rd-iv-experiments.md#instrumental-variables).

### Exploration criteria

- PX1-MECE · 1. Check that the siblings partition the full parent question along one axis with mutually exclusive cases. Pass: `Partition all shops by baseline staff: fewer than 20 FTE or at least 20 FTE.` Fail: `Partition all shops into large shops and New Jersey shops.`
- PX1-CANDIDATES · 1. Check that the candidates use substantively different evidence or comparisons across kinds. Pass: `Derive the counterfactual trend threshold, compare pre-policy employment series, and check the timing of other policies in the rulebook.` Fail: `Run the same before-after calculation three times under theory, data and institutions labels.`

## R4. Findings

Lead with the strongest substantive judgment and the decisive derivation. Explain the economic consequence gained through a weaker premise, stronger conclusion or fuller interpretation of the adopted result. A result already attaining that conclusion receives its affirmative derivation. Classify a finding by the evidence and its consequence:

- Scientific error: a contradiction of the adopted comparison, result, identifying condition, proof or source. Correct the inference or its producer.
- Missing economic interpretation: the reported facts are correct and the adopted evidence establishes a comparison, magnitude, discriminating prediction or implication that changes the reader's judgment. Derive it from the same result and revise the conclusion.
- Question requiring evidence: the consequential competing explanations or decisions share the currently observed predictions. State the evidence that tells them apart and the judgment supported by the current result. New research follows Requested work.
- Editorial candidate: wording or presentation changes the reading while preserving the established economic content. Apply WRITING.

Use the existing finding record for scientific errors and substantive interpretation findings:

```
Place and claim: submitted version, location, and exact claim
Evidence:        exact passage, failed restriction, calculation or valid counterexample
Consequence:     original and revised claim and interpretation using the same adopted result, sample, period, units and specification; for an erroneous result, its corrected value and changed judgment
Cause:           source / transformation / inference / presentation / execution
Repair:          exact edit at the producer and affected outputs
```

Rank improvements first by the effect on the original question and economic choice, then by restrictions removed and conclusions gained. A proposal that raises the value of the question, contribution, mechanism, results or structure ranks by its increment in [value V4](value.md#v4-ranking) and takes the four elements of [V5](value.md#v5-comments). A finding needs a determining theorem, saved calculation or original source. Quantify the gain in understanding or name the decision that changes; vocabulary changes, longer passages and additional labels for mechanisms are editorial or presentational changes in their own right. Reserve scientific findings for supported defects and interpretations. An assessment can find zero defects.

Repair the producing source, transformation, calculation or inference, then its affected consumers. Settle a contested finding against its original evidence. A referee response gives the substantive answer and exact revised locations through [result artifacts](../../econ-writing/references/result-artifacts.md#claims-coverage-and-requested-re-review).

For an authorized edit, match the current passage to the quotation before applying Repair. For a computation, preserve the original saved result or exit diagnostic before rerunning. Record the corrected outcome beside it in Consequence and state how the difference affects the judgment.

### Versioned sentence review

For the explicitly selected detailed manuscript path, retain the substantive
research judgment under R2–R4 and separately use the paragraph procedure's
[diagnostic review](../../econ-writing/references/paragraph-workflow.md#g3a-diagnose-the-detailed-manuscript-before-proposing-repairs).
Review the completed sentence against its actual preceding proposition,
frozen intent, argument and source commitments. Assess whether the declared
primary function is primary; whether secondary roles can be assigned to
another sentence; and whether the cited technique actually establishes a
comparison, qualification, alternative mechanism or other intended gain.
A classification that needs correction and an evident
scientific error are recorded as two kinds of finding.

The diagnostic return identifies the current unit generation, exact
quotation, kind of finding, argument or requirement references and evidence.
Identify an intent defect separately from a failure to realize that intent
in the manuscript. When an estimate, assumption and interpretation share a
sentence, consider a split when the conditions of the estimate remain
attached to it. Record the reason when the conjunction of clauses or a
formula makes splitting unhelpful. Likewise, a core reading view retains
an identification assumption, restricted population, precision measure,
institutional source or equilibrium condition that a reader needs to
establish the conclusion.

Complete and freeze the diagnosis before returning candidate repairs. Use
the diagnostic ID for each option, explain why the suggested option
addresses that evidence and retain its source and claim commitments. The
prose-review provider's span and protected-range information governs the
proposed edit; a surface finding authorizes wording changes, and the estimand,
identification assumptions, causal certainty, numerical result and population stay as established.
Revisions of scientific content follow the existing evidence and claim
review procedure. In the detailed ParagraphRun local review, the host returns a LocalDiagnosis
for writing:paragraph-review and holds the repair back, and the existing ParagraphRun
then calls writing:paragraph-repair-options using the frozen ledger. The
legacy LocalReview record containing a problem and repair together remains
readable in the ordinary path.

## R5. Versions, independence and decisions

Hold the target, inputs and criteria fixed in a comparison. Attribute changes to their actual sample, measurement, method or evidence. Reuse derivations whose target, evidence and review objective match. A user-authorized change in review objective starts a new assessment under its stated criteria. Reopen the affected claim after a determining change. Use general constructed cases in shared instructions and keep private examples and evaluation records in the project.

### Independent, blinded and comparative assessment

Use for an explicitly requested independent, blinded or comparative assessment. Ordinary review follows R1–R4 in the current agent. [TEAM](../../../runtime/TEAM.md#review-findings-and-independence) governs an assigned independent reviewer.

1. **Independence.** The reviewer works from a fresh context with the inputs the protocol allows and records prior exposure. For a requested comparison of review procedures or research answers, give each version the same original question, facts, saved results, length requirement, profile and exemplar access; assign anonymous labels, conceal version names, and present the pair with the common evidence and the intended reader's purpose. Retain the label assignments and actual outputs in the private evaluation record.
2. **Observed defect and proposed cause** are recorded separately; the explanation changes when passages or calculations contradict it.
3. **Criteria before results.** Set the requested review objective before inspecting compared outputs. Findings follow the criteria of [R4](#r4-findings) and ECONOMIST Requested work; an explicit impact-over-accuracy specification prioritizes impact, then assumption economy, conclusion strength and economic implications on the same target and evidence. Choice assessments use Selecting an action for contrasting structures and a concrete adopted action. Editorial reviews also assess whether the reader recovers the question, mechanism and result.
4. **Transfer assessment.** A requested transfer evaluation freezes shared rules before designated unseen material is opened, records prior exposure and uses the authorized evaluation budget. Harness improvements use shared reasoning rules; task answers and numeric keys stay in evaluation records.
5. **Separate outcomes.** Explanation of the development case, choice in the new case and the resulting outcome are assessed separately, from actual returned calculations and artifacts. Judge a pair by the answer to the question, its economic reason, the economically relevant magnitude and the implications the evidence supports, grounded in quotations, quantities, populations and conditions. An answer fails on an unsupported claim, a broadened estimand or changed population, scale or premise, an asserted mechanism with observationally equivalent alternatives, or a missing comparison that prevents the reader's decision. An equivalent meaning expressed more briefly retains its merit. Procedure changes and passed format checks establish implementation; returned research answers establish the effect on interpretation.
6. **Disposition.** The coordinator decides using the findings; a comparison missing the variation or evidence needed to answer the question goes back to the result owner.

## R6. Delivery

Deliver under [WRITING](../../../runtime/WRITING.md) with the strongest finding and comparison first. Ground each criticism in the submitted claim and give the proposed improvement or the exact repair with its corrected result. Keep the comparison, magnitude and conditions that establish each decisive claim beside that claim; routine computation, work counts and execution records belong in the worksheet or work report. For choices, derive the different recommendations from changed economic settings and adopt one action. Review the affected inference and outputs after a substantive change. For `assess+repair`, return the corrected artifact and locations.
