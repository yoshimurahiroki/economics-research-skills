---
name: econ-knowledge
description: Retrieve local economics knowledge and host-provided domain sources with their required prerequisites. Retain external source bodies and versions in existing task outputs and connect them to research decisions and arguments.
---

# Economics knowledge

The knowledge library supplies the definitions, equations, model conditions and worked examples that step 3 of the [economist's procedure](../../runtime/ECONOMIST.md) needs. Retrieve the determining result before using it. Prefer results delivering the same conclusion under weaker sufficient restrictions, and derive their strongest economic implications under ECONOMIST Economic priority.

When the task asks for the direction of an effect in a stated model, run [econ-knowledge:verify](references/verify.md) on the worksheet's Model block. State the returned sign directly in the answer.

```sh
python3 skills/econ-knowledge/scripts/knowledge.py search --query "<economic interaction>" --limit 6
python3 skills/econ-knowledge/scripts/knowledge.py plan UNIT-ID --read --focus
```

Record the retrieved unit IDs in the worksheet. Follow the [retrieval procedure](references/retrieval.md) to list fields and reuse saved units and their prerequisites.

<!-- BEGIN GENERATED MODES -->
## Registered operations

- `lookup`: Retrieve the economics definitions, derivations, model conditions or worked examples needed by the current specialist.
- `verify`: Derive the sign of a comparative static in a stated economic model.
<!-- END GENERATED MODES -->
