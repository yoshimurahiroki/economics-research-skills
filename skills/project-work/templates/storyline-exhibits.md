# Storyline and exhibits

Use this record in A4–A6 of the [six stages of data analysis](../../econ-data/references/workflow.md#six-stages-of-data-analysis). Copy the table to the project work record. Before running candidate analyses, assign each exhibit a stable ID and record the claim and its question, primary specification, data, placement reason and condition for changing the storyline. List candidate specifications and their substantive comparisons in the run record.

## Storyline and exhibit plan (A4)

| Claim | Exhibit | Question | Primary specification | Data | Placement reason | Condition for changing the storyline |
| --- | --- | --- | --- | --- | --- | --- |
| The change in employment in New Jersey exceeds that in Pennsylvania. | Figure 1 | How does mean employment change in each state after the wage increase? | Difference of equally weighted state means of within-store FTE changes | `employment-v1.csv`, same eight stores before and after | Main text: establishes the descriptive state contrast | A zero or negative contrast in the common population changes the claim to the observed direction. |

For a DiD claim, give the estimand and comparison group, reference period, aggregation, sample, weights and identifying restriction in the primary specification. For a descriptive claim, give the unit, measure, population, denominator and aggregation. Specify candidate analyses by the question they answer. The primary specification and the conditions for changing the storyline precede estimation. Define candidate acceptance by the claim's substantive comparison; record contrary evidence and revise the claim when its condition holds.

## Analysis runs and adoption (A5)

Add one row for every analysis run. Record failed runs and unused candidates in the same table. Record the input version and saved result path or failure record. Each exhibit uses one saved result file as its numerical source; retain the result ID and the adoption decision for that exhibit. Generate results in English in paper format.

| Run ID | Exhibit | Candidate specification and comparison | Data | Saved result or failure | Adoption decision and reason | Placement |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | Figure 1 | Common eight stores, equally weighted state means of within-store changes | `employment-v1.csv` | `employment-change-v1` (saved two-state summary) | Adopt: matches the question and the common-store population | Main text, Figure 1 |
| R2 | Figure 1 | Conditional means by baseline employment group | `employment-v1.csv` | Work record, descriptive comparison round 2 | Retain: answers the size-composition question | Work record |

The entries illustrate the synthetic [employment example](../../econ-writing/references/models/research-publication/workflow.md). Record actual paths and result IDs in a project.

## Final inference and minimum robustness (A6)

After adopting and placing the main exhibits, record the inference and the minimum additional exercises needed for their claims. Choose appendix items by their role in the storyline.

| Claim or exhibit | Question addressed | Inference or robustness specification | Saved result | Implication and placement reason |
| --- | --- | --- | --- | --- |

When evidence changes the storyline, keep the previous plan and run records, record the change and revise affected claims and exhibits in A3–A5 before completing A6.
