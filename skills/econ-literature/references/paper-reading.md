# Paper-reading sheet

Fill this sheet for each paper read for a task. Read the introduction, the conclusion and the section structure first, then follow each part to the section, equation, table, figure or proof that establishes it; use the abstract for orientation. Then complete the checklist for the paper's method: [empirical](read-empirical.md), [theory](read-theory.md) or [structural](read-structural.md), combining them when the paper uses several.

For a paper in the exemplar library, get the hash-based `DOC_ID` from `python3 skills/econ-writing/scripts/exemplars.py list`. Retrieve paragraphs with their pages and saved unit IDs using `python3 skills/econ-writing/scripts/exemplars.py passages --doc DOC_ID --query 'outcome label' --query 'identification term'`. Reread `DOC_ID:N` with `passages --doc DOC_ID --unit N`.

```
Paper:                 author (year), title, venue, edition / version, DOI
Question:              actors, their choices, the outcome, and why this industry, institution or period
Economic outcome:      the choice or outcome the paper measures, with its magnitude
Method:                theory / data / estimation / identification, with the section that sets it out
Results:               each main quantity with population, sample, units, estimator and interval, or each proposition
                       with its domain; table, figure or equation number
Implications:          what the results establish about the actors' choices, and through which comparison or mechanism
Contribution:          the advance over the cited literature, stated as the comparison the paper makes
Passages read:         section and page of every claim above
Open dependencies:     appendix, cited result or code still needed, and why
```

Rules:

- A full reading covers the whole body and the requested appendices; an explanation states the premises the argument uses and the evidence for them.
- Estimates are interpreted with their population, sample, outcome, comparison, estimator and inference; propositions with their domain, quantifiers and proof.
- Implementation work also reads the authors' code or the official API that the paper uses.
- One study keeps one identity across its working-paper and published editions; differences between editions are recorded.
- Originals, extracted text and notes stay in the user's private records.

Provide the filled sheet to the step that asked for it: design (econ-design), calculation (econ-data), assessment (econ-review) or writing (econ-writing, which also explains papers in five points).
