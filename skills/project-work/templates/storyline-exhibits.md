# Storyline and exhibits

Use this record in A4–A6 of the [six stages of data analysis](../../econ-data/references/workflow.md#six-stages-of-data-analysis). Copy the table to the project work record and carry its claims into the [W2/G1 plan](../../econ-writing/references/paper-workflow.md#w2-section-plan). Before running candidate analyses, assign each exhibit a stable ID and record the claim and its question, primary specification, data, placement reason and condition for changing the storyline. List candidate specifications and their substantive comparisons in the run record. Each placement reason gives the question raised by the preceding claim, the next proposition the exhibit is intended to establish, and why the reader needs it here. The first claim takes its question from the research question; parallel exhibits can answer the same question.

## Storyline and exhibit plan (A4)

| Claim | Exhibit | Question | Primary specification | Data | Placement reason | Condition for changing the storyline |
| --- | --- | --- | --- | --- | --- | --- |
| The change in employment is larger in the treated group than in the comparison group. | Figure 1 | How did employment change in the two groups after treatment? | Difference of equally weighted group means of within-store FTE changes | `employment-v1.csv`, same eight stores before and after | Main text: the intervention raises the question of how employment changed in the two groups; Figure 1 establishes the descriptive contrast that the explanation must account for. | A zero or negative contrast in the common population changes the claim to the observed direction. |

For a DiD claim, give the estimand and comparison group, reference period, aggregation, sample, weights and identifying restriction in the primary specification. For a descriptive claim, give the unit, measure, population, denominator and aggregation. Specify candidate analyses by the question they answer. The primary specification and the conditions for changing the storyline precede estimation. Define candidate acceptance by the claim's substantive comparison; record contrary evidence and revise the claim when its condition holds.

For each estimate, link the A4 record of the estimand, identifying restrictions, assignment and sampling units, and shock dependence. Use that record to choose the package inference option (standard error type, clustering level) in A4 and document it with the A5 run.

## Analysis runs and adoption (A5)

Add one row for every analysis run. Record failed runs and unused candidates in the same table. Record the input version and saved result path or failure record. Each exhibit uses one saved result file as its numerical source; retain the result ID and the adoption decision for that exhibit. In Adoption decision and reason, give the question that follows from the preceding current claim, the proposition the result establishes and the reason for its placement. A5 holds the run and adoption history and the revision rounds. Keep the current adopted claim and exhibit sequence in A4 and W2/G1; when adoption changes, carry the new claims to that sequence and retain the old conditions and results in the history. Generate results in English in paper format. Run each estimate through the ERS runner or the official package call that covers the specification, with the package's own standard errors and clustering; a hand-written estimator, variance, bootstrap or clustering procedure is prohibited where a runner or package covers it, and a project implementation records why the step lies outside every runner and package.

| Run ID | Exhibit | Candidate specification and comparison | Data | Saved result or failure | Adoption decision and reason | Placement |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | Figure 1 | Common eight stores, equally weighted group means of within-store changes | `employment-v1.csv` | `employment-change-v1` (saved two-state summary) | Adopt: the intervention raises the question of group changes in employment; the common-store contrast establishes the observed difference the explanation must account for. | Main text, Figure 1 |
| R2 | Figure 1 | Conditional means by baseline employment group | `employment-v1.csv` | Work record, descriptive comparison round 2 | Retain: the observed difference raises the question of how much store size contributes; this run compares changes by initial size. | Work record |

Record each estimation round in a second table: the results read, the question they raised, the descriptives run in A2, the change to the hypotheses (A3) and the specification (A4), and the runs it triggered. Mark the stopping round, which left the hypotheses and the specification unchanged.

| Round | Result read and question raised | Descriptives added (A2) | Change to hypotheses (A3) and specification (A4) | Runs | Stop |
| --- | --- | --- | --- | --- | --- |
| 1 | The common-store contrast is positive; the contribution of baseline store size is open. | Conditional means by baseline employment group (R2). | None to the hypotheses; the specification keeps equal store weights. | R1, R2 | Yes |

The entries illustrate the synthetic [employment example](../../econ-writing/references/models/research-publication/workflow.md). Record actual paths and result IDs in a project.

## Minimal robustness (A6)

After the A5 loop stops, record the short list of exercises that could change the direction or magnitude of a claim, plus those the user requests. In Implication and placement reason, give the question the preceding result raises about its interpretation, the proposition the additional exercise establishes and why it belongs here. Choose appendix items by their role in the storyline.

| Claim or exhibit | Question addressed | Robustness specification | Saved result | Implication and placement reason |
| --- | --- | --- | --- | --- |

When evidence changes the storyline, keep the previous plan and run records, record the change and revise affected claims and exhibits in A3–A5 before completing A6. Update the current claim sequence, placement reasons, dependent paragraph questions and topic sentences, exhibit bindings and implications under W2/G1. Follow the existing prerequisite and paragraph dependency relations to locate those affected units. For example, when the treated group's outcome grew by at most the comparison group's growth, the next comparison decomposes the observed aggregate contrast into its component margins. Questions premised on a positive contrast belong to the earlier plan. Keep the earlier claim, conditions and figures with that plan's adoption history.
