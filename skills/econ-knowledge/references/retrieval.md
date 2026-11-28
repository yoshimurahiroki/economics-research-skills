# Knowledge retrieval procedures

## Domains and search

Use the [retrieval program](../scripts/knowledge.py): `domains`, `search --domain DOMAIN --query TEXT --limit 8`, then `read ID...`. Use known IDs directly. Omit `--domain` for cross-field questions or after an empty restricted search; inspect the returned purpose, definition and economic object before declaring a gap. Repeat `--query` for independent questions sharing the same scope.

Search ranks body sections alongside IDs, classifications, normalized bilingual concepts, economic actors, mechanisms, measured outcomes and identification methods. Inspect `matched_concepts` and definition owners for ambiguous terms. For a body match, `matched_section` gives the heading, body path and SHA-256, line range, snippet and any model contract IDs named in that section. Each body search candidate's `plan` identifies the selected and required knowledge units, model contracts and unresolved conditions. Use those IDs with `plan ID... --read` or bounded `read` to obtain the determining bodies and prerequisites. When `related_from` points to a related or alternative unit, check the reported relation ID and applicability conditions before adopting its result.

Exact unit IDs, model contract IDs and recognized JEL codes use the metadata search. Add `--metadata-only` to rank other queries without opening the bodies. The default body search builds its section index on first use and reuses it for later queries in the same reader. In the result's retrieval record, `body_index` reports the number and bytes of indexed local body files in place of their individual file records. Missing or stale bodies appear in `body_unavailable_ids`; their metadata remains searchable. Regenerate a stale source collection using the canonical build procedure below before relying on its body.

Choose the query from the original question: who chooses what, which constraint or interaction changes, what the adopted estimand measures, and which competing explanation the observations can discriminate. Use method and study names to retrieve their original definitions, identifying conditions or derivations. Select the unit whose result determines the prediction, measurement or economic interpretation.

## Concepts and classifications

`concepts --query TEXT` outputs bilingual labels, aliases, definitions and mappings. Queries also accept JEL codes/groups; inspect `matched_jel_codes` alongside substantive coverage. STW mapping types are `exactMatch`, `closeMatch`, `broadMatch`, `narrowMatch` and `relatedMatch`; retain the local definition ID for each meaning.

Mappings attribute ZBW's [STW](https://www.zbw.eu/stw/version/latest/download/about.en.html), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with recorded source versions. Local Japanese labels and judgments are authored here. The [STW–JEL crosswalk](https://www.zbw.eu/stw/version/latest/mapping/jel/about.en.html) is [CC0](https://creativecommons.org/publicdomain/zero/1.0/) and targets edition `20210225`; current codes/labels come from the [AEA tree](https://www.aeaweb.org/econlit/classificationTree.xml). Classification locates a field; preserve the local definition when one external label maps to several local objects.

## Unknown terms and local institutions

When the local concept catalog and determining source are insufficient for an unfamiliar term, use the `landscape` mode of the [literature procedure](../../econ-literature/references/literature-methods.md#initial-map-and-successive-rounds). Begin with broad overviews or encyclopedic indexes for names, then specialized definitions and teaching material, surveys and original studies or official definitions. A summary gives the next query; the claim rests on the original definition or passage. Reuse the local concept/definition ID when the economic object matches.

Record the native term exactly as it appears, language, translation/aliases, abbreviation, previous institutional name, JEL if applicable, jurisdiction, applicable dates and source locator (edition/document ID and page/section). Verify what the term measures or legally denotes. For example, Japan's active job openings-to-applicants ratio needs its official definition, coverage and period; another country's vacancy-to-unemployment ratio is a distinct series. Keep same-label terms with different institutions, periods or denominators as separate term IDs. Include the original term and observed aliases in the next search with `derived_from` pointing to that term ID, and retain the provenance for the candidate source.

## Read selected units

`read ID... --limit 16000` outputs complete selected units and topologically ordered prerequisites in bounded pages. Follow `next_offset` with the same IDs/limit and `--offset VALUE --expected-sha256 HASH`. Offsets count Unicode characters; a changed stream requires requesting the body again. The default call outputs the full structured interface. Task-bound pages use `--restore` to preserve cache state.

`relations ID... [--type TYPE]` shows typed links. `plan ID... --context KEY=VALUE` retrieves understanding prerequisites, applicable implementation dependencies and assumption-definition bodies; supply the conditions established by the adopted problem. Inspect relation applicability and resolution status. The operation determines which alternative and related IDs to consult.

For small closures use `plan ... --read`; for larger ones supply `required_ids` to bounded `read`. Cycles or unavailable required bodies output the status `read_blocked` and an empty body list. Repair the graph or expand the snapshot before use. The declared closure defines the scope of a selected export. Flat snapshots use `--base knowledge/references` before the subcommand. Direct readers use the collection's `domains.json`, selected domain index, `selection.json` when present, and `units/ID.md`; retain manifest/runtime identity. Native plugin and extracted runtime collections live at `knowledge/references`; source and deployed repositories retain the canonical Skill collection. Cloud readers in direct retrieval mode use the installed entrance's pinned Git references, for applicable semantic relations and model contracts, and fetch each selected body and its true prerequisites at that same revision.

Relate the retrieved result to the [worksheet](../../../runtime/WORKSHEET.md): in step 3, use Knowledge units, Key condition and Prediction and competing prediction to record the unit IDs, the determining theorem or definition and its application to the case. Compare the unit's actors, choices, target population, observation and measurement rules, units and assumptions with those in the study. In step 6, cite the same IDs in the relevant comparison, magnitude or decision field and derive what the adopted observations establish under those conditions. When borrowing a study's order of exhibits, select the comparison that establishes the current study's main claim; a common method or subject alone supplies neither the population nor the identifying evidence for that claim.

## Model contracts and execution

`method --method METHOD --design DESIGN --stage STAGE` retrieves defining knowledge at contract stage and adds execution or interpretation knowledge at compose/review. The design and causal selectors call it automatically. `--implementation` must match an implementation-bound contract; otherwise automatic selection uses common design knowledge. `--model` identifies a structural model: its matching contract is required, and a missing/mismatched contract reports `source_required` and an empty body list. `--contract` selects the named contract. Contract selection follows the binding of the requested model or method, even when contracts share prerequisites.

`--context KEY=VALUE` supplies established applicability conditions. Additional `--knowledge-id ID`, or selector `knowledge_ids`, augments the curated requirements with local or task-external knowledge and its prerequisites. A method outside the registry needs a saved applicable source before adoption.

`plan MC-ID` follows the contract's units, equations and applicable dependencies. Retrieve complete defining and equation bodies; compare actors, timing, feasible choices, target and identifying observations before adopting the model. Use additional unit IDs from applicable application links when the calculation requires them.

Reuse the interpretation units returned at compose/review and their existing prerequisites. For a comparative static, relate the sign region, equality threshold and boundary solution from the adopted model to the case and the decision it supports. For a calculation using standard parameters, record the model setting, formula, unit and source of each parameter; identify the result as a calculation from those parameters. An estimate or measured case value comes from the adopted case evidence. Select the determining support from the existing search, relations and contracts. Send a gap that changes the decision to econ-literature through the existing source procedure.

The contract availability codes are `theory_reference`, `numerical_example`, `internal_runner`, `internal_function` and `external_official_api`. These describe interfaces, while actual execution establishes installation, convergence and results. `selection_binding` connects `model_contract_id` in `research_causal.py select` to the registered model/implementation. The selector validates its target, conditions, algorithm and implementation and preserves proposed specification changes for adoption. Unbound theory/callable contracts output `implementation_required`; execution is skipped.

An empty `implementation` list supplies a mathematical contract for econ-data to derive or calculate. Registered bindings use their declared engines/dependencies; examples supplied as source references use their canonical source URL and hash. Retain inputs, specification and actual outputs through the existing research result. Select or compare methods under the economist's procedure; pass a determining source gap to econ-literature and resume its consumer afterward.

## External domain sources

Discover the source using the host's actual skill/knowledge catalog. Retrieve the chosen resource and its required prerequisites through all returned pages. Use its exact locator and source version.

`acquire --task TASK --root PROJECT --source FILE` retains the body in existing task outputs. The source JSON supplies `provider`, `knowledge_id`, `version`, `title`, `domain`, nonempty `applicability`, `body`, `locator`, and `retrieval` with actual tool/arguments. A complete single-page `skills.read` response is valid as `retrieval.result`. For multiple pages join their original bodies and retain cursor arguments. Optional `prerequisites`, `model_contract_ids`, `inputs` and `outputs` record where the analysis uses the source.

Identical acquisition reuses the immutable output. Register its returned current `reference` and immutable `saved_reference`, with their required prerequisites, to the adopted decision/argument. A source update changes its consumers through existing reference impact; scientific authority rests with the underlying evidence. Full external bodies stay in task outputs outside the plugin.

Use `search --task TASK --root PROJECT --query TEXT` for local/acquired metadata and `plan ID... --task TASK --root PROJECT --read` for their bodies. An unreadable prerequisite must be acquired first. `read ... --as-sources` outputs exact bodies/versions in the argument source-catalog format; reuse existing matching sources.

## Versioned reuse and continuation

Task-bound retrieval activates `requested_local_state_helper_operation` and uses the existing [state owner](../../../harness/state.md); ordinary lookup runs independently of the state store. `read ID... --task TASK --root PROJECT` caches local bodies as `knowledge:ID` in a running task. Matching body/catalog/manifest/retrieval versions reuse them; changed versions outputs current bodies. `--restore` retrieves originals in read-only mode and works after completion. `--as-sources` also preserves state.

At stage changes, reuse full matching text in context and refresh the dependencies that changed. After context loss, recover applicable instructions and adopted choices through TEAM, then restore the needed bodies. Repair stale generations or prerequisite cycles before dependent use.

## Canonical content and distribution

After editing the catalog metadata or chapter text, run `knowledge.py build` and distribute the saved generation with the existing exporter or synchronizer. The runtime package places the collection once at `knowledge/references` and keeps the manifest, selected indexes, prerequisite bodies and `runtime.json`. Selected snapshots record their closure in `selection.json`, and the reader verifies those versions and boundaries. The generator cites repository files as ``Label（Author (Year), Title, `path`）``, with paths relative to the repository root.
