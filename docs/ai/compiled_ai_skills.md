# Economics operation index

Generated from registry/operations.json. Support continues the adopted task.

## Read the pending operation

Use `python scripts/route_registry.py index` to select an operation and `read OPERATION --stage STAGE` to retrieve its rules. The CLI supplies condition, pagination, restoration and installed-layout options.

- [econ-design / design](../../skills/econ-design/SKILL.md): Choose a research question, model, identification strategy, study design or policy action.
- [econ-data / execute](../../skills/econ-data/SKILL.md): Acquire, transform, join, calculate, estimate or change research data and code.
- [econ-data / equity](../../skills/econ-data/SKILL.md): Evaluate Japanese, US and overseas equities from public filings, IR and market observations; estimate competition, compute sustainable cash flows, reverse valuation, after-tax investment decisions and news-driven changes.
- [econ-literature / investigate](../../skills/econ-literature/SKILL.md): Find and select source information that answers a research question or supplies evidence for a citation. For an unfamiliar field or several open issues use the landscape procedure; on explicit monitoring requests use the official-media procedure.
- [econ-writing / compose](../../skills/econ-writing/SKILL.md): Compose academic prose and research materials from the adopted sources. For a manuscript with requested requirements, sentence intent and version history use the versioned manuscript procedure.
- [econ-writing / revise](../../skills/econ-writing/SKILL.md): Revise supplied prose for natural Japanese or spoken explanation. Use for requests to clarify meaning, remove translation artifacts, explain the point aloud or shorten the text. Use this operation also for explicitly requested manuscript revision comparison and its integrated finish check.
- [econ-writing / translate](../../skills/econ-writing/SKILL.md): Translate supplied prose into natural Japanese or English with source attribution under WRITING.
- [econ-writing / convert](../../skills/econ-writing/SKILL.md): Convert adopted content into a paper, slides, research site or requested format.
- [econ-writing / guidance](../../skills/econ-writing/SKILL.md): Explain a concrete writing decision and show the needed revision.
- [econ-writing / explain](../../skills/econ-writing/SKILL.md): Explain a paper, theory, institution, method or result through its question, mechanism, evidence and answer.
- [econ-writing / profile](../../skills/econ-writing/SKILL.md): An explicit request activates creation or revision of a reusable writing profile.
- [econ-review / assess](../../skills/econ-review/SKILL.md): Derive the strongest economic answer to the original question under the weakest sufficient premises; correct evident errors under ECONOMIST Economic priority.
- [econ-review / assess+repair](../../skills/econ-review/SKILL.md): Strengthen and complete the original economic answer under the weakest sufficient premises; repair evident errors within the authorized artifact.
- [econ-knowledge / lookup](../../skills/econ-knowledge/SKILL.md): Retrieve the economics definitions, derivations, model conditions or worked examples needed by the current specialist.
- [econ-knowledge / verify](../../skills/econ-knowledge/SKILL.md): Derive the sign of a comparative static in a stated economic model.
- [project-work / contribute](../../skills/project-work/SKILL.md): Complete an assigned project contribution from its adopted economic model through research, calculations, consultation drafts and actual artifacts.
- [project-work / manage](../../skills/project-work/SKILL.md): Manage a project or shared portfolio through its economic decision, evidence, work, resources, authorized changes, outcomes and handover.
- [project-work / consult](../../skills/project-work/SKILL.md): Carry an engagement for a client's decision through intake terms, the decision, required economic quantities, deliverables, acceptance and handover in that order.
- [project-work / clarify](../../skills/project-work/SKILL.md): Clarify requested task requirements, scope or work approaches; compare consequential alternatives and complete the adopted brief or specification.
- [project-work / prompt](../../skills/project-work/SKILL.md): Create, rewrite or improve an explicitly requested execution prompt from the user request or supplied draft. Preserve technical instructions, inputs, outputs and validation examples.
- [econ-review / code](../../skills/econ-review/SKILL.md): Explicitly review, debug or simplify research code for estimation, simulation, data pipelines or valuation.
- [econ-review / advise](../../skills/econ-review/SKILL.md): Advise on raising the research value of an idea, plan, result, model, draft or talk: choose the upstream problem, map the contribution, rank improvements by the value they add and deliver comments with place, operation, knowledge and value.
- [econ-data / run](../../skills/econ-data/SKILL.md): Run, reproduce or regenerate a project's analysis pipeline, tables or figures.
- [project-work / skill](../../skills/project-work/SKILL.md): Create, revise or install an ERS skill, operation, reference, profile or template.
- [project-work / init](../../skills/project-work/SKILL.md): Start or set up a new research project or repository.

Compatibility names:

| Name | Destination | Selection |
| --- | --- | --- |
| econ-workflow | boundary | required_rules=core.all; resolve_owner_by=requested_final_operation |
| econ-assertive | econ-writing:guidance |  |
| econ-edit | econ-writing:revise |  |
| EDIT | econ-writing:revise | default_input=immediately_preceding_answer |
| econ-handoff | handoff | requested_section=Handoff; required_rules=core.all, team.resumption; resolve_owner_by=existing_result_owner |
| econ-style | econ-writing:profile |  |
| explain-before-shorten | econ-writing:revise |  |

## Select the next reference

Choose the operation above, then the applicable field or method below. Consult the full text of the selected body and its prerequisite rules. An index supplies locations; the linked body supplies the method.

- [design-methods](../../skills/econ-design/references/designs.md)
- [data-implementation](../../skills/econ-data/references/implementation.md)
- [models-causal](../../skills/econ-design/references/causal-models.md)
- [models-markets](../../skills/econ-design/references/market-models.md)
- [models-dynamic](../../skills/econ-design/references/dynamic-models.md)
- [models-macro-extended](../../skills/econ-design/references/macro-models.md)
- [models-dsge](../../skills/econ-design/references/dsge-models.md)
- [models-numerics](../../skills/econ-design/references/numerical-models.md)
- [econ-knowledge](../../skills/econ-knowledge/SKILL.md)
- [research-execution](../../harness/research.md)
- [result-artifacts](../../skills/econ-writing/references/result-artifacts.md)

For local or extracted runtimes, go directly to a known `read OPERATION --condition CONDITION`. `index --operation OPERATION` lists its conditions and bodies; `index --resource RESOURCE_ID` lists a method hierarchy and prerequisites. `read RULE_ID` displays that rule with its prerequisites.

