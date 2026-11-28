# Review procedure

Derive the weakest sufficient premises and strongest supported conclusion for the requested economic target. Review quality prioritizes economic impact, assumption economy, conclusion strength and deep economic implications. Apply [Economic priority](../../../runtime/ECONOMIST.md#economic-priority) to findings, objections and further work. Preserve the user's question, fixed specifications and actual evidence; reuse saved work in the existing worksheet.

## R1. Target

Record the artifact/version, original research question, actual submitted claims and requested use, with their locations or user source tags. Review those claims and the submitted design. Criticism addresses a concrete assertion or proposed operation from that material. Treat assistant-selected implementations as proposals to explain directly. Carry the original question through the review. Classify the claim as a description or coefficient, causal effect, prediction, theoretical result, recommendation, numerical or implementation result, or presentation. Reconstruct the comparison, target, relevant conditions and evidence for each consequential claim. A factually correct sentence can give the reader the wrong answer when it omits a comparison, supported economic implication or competing explanation that changes the judgment. `assess` delivers the judgment; `assess+repair` also changes the authorized artifact.

## R2. Rebuild the economist's chain

Recover the [economist's chain](../../../runtime/ECONOMIST.md): question → target → supporting result → case evidence → conclusion. Improve that chain in one derivation review:

1. Retrieve the theorem, method card or saved calculation that carries the central conclusion. Recover the decisive derivation for the original question. Reconstruct the actual observations or choices, common outcome, units, population and period for the comparison. For quantitative interpretations, use a relevant baseline, range or decision threshold from the adopted evidence.
2. Compare the result with the predictions at stage 3. Explain the behavior or constraint that determines the result; when competing explanations predict the same observation, identify the predictions shared by them and the observations where their predictions diverge. Match those predictions to the saved evidence, recording which explanations it supports, contradicts or leaves observationally equivalent. For a descriptive summary or a fixed model deduction, establish the requested comparison or implication from its own evidence or premises.
3. Remove restrictions dispensable for the conclusion. Use a determining theorem, source or calculation to establish both the gain and its domain: additional economic settings where the conclusion holds, or a stronger concrete statement derived from the adopted premises. For example, a classification of institutions serves the claim when the rule used to assign institutions matches the change that defines the estimand. Compare a consequential competing classification with that rule before choosing.
4. Record the strengthened answer and its determining derivation in Result against the predictions, Magnitude and Decision of the [worksheet](../../../runtime/WORKSHEET.md#6-interpretation-and-decision), selecting the fields relevant to the claim, with source tags. State the conditions that change the substantive conclusion and the implication for behavior, mechanism, efficiency or institutional choice. Repair evident errors at their producer under Economic priority and complete the answer.

Explicit model premises support their derived model conclusions; factual claims use case evidence. A new premise is an explicit change in the derivation. Requested targets and specifications determine the interpretation being strengthened.

## R3. Checks by kind of claim

Select the applicable row and determining reference. Inspect saved evidence first. Derive the requested result with saved evidence and the adopted theorem under ECONOMIST Requested work. Additional statistical exercises are selected by an explicit user request.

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

Complete the strongest economic conclusion answering the original question. An explicitly requested diagnostic is interpreted against its own null and target under ECONOMIST Requested work.

Choose the causal method from the assignment recorded in the source.

- For random assignment, use [experiments](../../econ-design/references/causal-models/rd-iv-experiments.md#experiments). For assignment at a known threshold, use [regression discontinuity](../../econ-design/references/causal-models/rd-iv-experiments.md#regression-discontinuity).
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

Rank improvements first by the effect on the original question and economic choice, then by restrictions removed and conclusions gained. A finding needs a determining theorem, saved calculation or original source. Quantify the gain in understanding or name the decision that changes; vocabulary changes, longer passages and additional labels for mechanisms are editorial or presentational changes in their own right. Reserve scientific findings for supported defects and interpretations. An assessment can find zero defects.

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

## R5. Versions and decisions

Hold the target, inputs and criteria fixed in a comparison. Attribute changes to their actual sample, measurement, method or evidence. Reuse derivations whose target, evidence and review objective match. A user-authorized change in review objective starts a new assessment under its stated criteria. Reopen the affected claim after a determining change. Requested independent or blinded work follows [oversight](oversight.md).

For a requested comparison of review procedures or research answers, give each version the same original question, facts, saved results, length requirement and applicable profile and exemplars. Conceal version names from the reader. Judge the pair by the answer to the question, its economic reason, economically relevant magnitude when applicable and the implications the evidence supports. Ground the judgment in quotations, quantities, populations and conditions. A broadened estimand, incompatible comparison or unsupported mechanism is a substantive error; a missing comparison that prevents a decision is a substantive omission. An equivalent meaning expressed more briefly retains its merit. Use general constructed cases in shared instructions and preserve private examples and evaluation records in the project. Apply the existing review and disposition procedures for the comparison.

## R6. Delivery

Deliver the strongest substantive judgment on the original question, its decisive economic reason and its consequence in affirmative clauses. Lead with the finding and comparison that most change the conclusion. State what is compared in the user’s terms and give each paragraph one economic point that changes the judgment. Ground each criticism in the submitted claim and give the proposed improvement or the exact repair and corrected result. Keep the comparison, magnitude and conditions that establish each decisive claim near that claim in the reader's text; routine computation, work counts and execution records belong in the worksheet or work report. For choices, derive the different recommendations from changed economic settings and adopt one action. Review the affected inference and outputs after a substantive change, then deliver the result under [WRITING](../../../runtime/WRITING.md). For `assess+repair`, return the corrected artifact and locations.
