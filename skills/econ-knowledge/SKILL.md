---
name: econ-knowledge
description: Retrieves local economics knowledge (definitions, equations, model conditions and worked examples) with its prerequisites, keeps external source bodies and versions with the task outputs, and checks the sign of an effect in a stated model. Use when a step needs a textbook definition, theorem, standard result or parameter value, or when another skill's step calls for knowledge units.
---

# Economics knowledge

The knowledge library supplies the definitions, equations, model conditions and worked examples that steps 3 and 6 of the [economist's procedure](../../runtime/ECONOMIST.md) need. Select knowledge from the economic actors, interactions, constraints, estimand and competing explanations that determine the original question. Retrieve the theorem, definition or prediction that the case needs and compare its domain and conditions with the adopted evidence. Prefer results delivering the same conclusion under weaker sufficient restrictions, and derive their strongest economic implications under ECONOMIST Economic priority.

When the task asks for the direction of an effect in a stated model, run [econ-knowledge:verify](references/verify.md) on the worksheet's Model block. State the returned sign with its determining parameter region or boundary when it changes the conclusion.

```sh
python3 skills/econ-knowledge/scripts/knowledge.py search --query "<economic interaction>" --limit 6
python3 skills/econ-knowledge/scripts/knowledge.py plan UNIT-ID --read --focus
python3 skills/econ-knowledge/scripts/knowledge.py read UNIT-ID --focus
```

`--focus` reads the named bodies and lists their prerequisites by ID; `plan` names the model contracts of the chosen IDs and lists the contracts of prerequisites by ID. A known ID goes straight to `read`, and the search step is skipped. To add a unit, use the [canonical content procedure](references/retrieval.md#canonical-content-and-distribution).

Record the retrieved unit IDs and the prediction or definition they supply in worksheet step 3, then connect the adopted comparison to the determining knowledge and its economic implication at step 6. Follow the [retrieval procedure](references/retrieval.md) to reuse saved units and their prerequisites, with interpretation knowledge from method contracts.


For an unfamiliar local institution or term, first use [native terms and institutions](references/retrieval.md#unfamiliar-terms-and-local-institutions). The literature inquiry owns external definitions and editions that remain open; return the native name, applicable jurisdiction, evidence locator and remaining doubt to the selecting economic task. A verified local unit settles the term, and the literature map stays as it was.

<!-- BEGIN GENERATED MODES -->
## Registered operations

- `lookup`: Retrieve the economics definitions, derivations, model conditions or worked examples needed by the current specialist.
- `verify`: Derive the sign of a comparative static in a stated economic model.
<!-- END GENERATED MODES -->
