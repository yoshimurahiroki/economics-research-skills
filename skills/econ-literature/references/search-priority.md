# Select literature by fit, venue and execution date

## Establish the comparison

Recover the requested population, intervention, outcome, mechanism, estimand and research design. A request for directly matching studies retains studies whose inspected body establishes that match. Before searching, record the scope, requested selection count and comparison axes. Search the existing source corpus first. Expand one source or field at a time and retain stable study identities. A requested additional search acquires new sources, queries, years or citation links.

Use the single journal and working-paper classification owned by the literature source implementation. `research_sources.py search-plan --field FIELD --output DIR` outputs the selected field, aliases, explicit leading-journal boundary and execution-date windows; repeat `--field` for a cross-field question. Apply the user-adopted venue order, with [Economists Japan](https://sites.google.com/site/economistsjapan/journals) and [RePEc](https://ideas.repec.org/top/top.journals.all.html) as source references. Keep a ranking source's date with its provenance. Update a changed journal name, official destination or field classification when the current search encounters it.

## Compute the search periods

Use the R0–R3 periods that `search-plan` computes from the execution date. Start with R0 at the five leading economics journals and the selected fields' leading journals, alongside new W1 and relevant W2 papers. Expand through R1 and R2 for papers on the same question. Use R3 and the selected studies' citations to retrieve foundational theory, identification and estimation papers.

## Rank the matching studies

Verify direct subject fit first. Within directly matching candidates, use this order: published or forthcoming papers in the five leading economics journals; published or forthcoming papers in the field's leading journals; recent, directly matching W1 papers; major field journals and relevant W2 papers; other matching journals and working papers. Within a venue tier, prioritize substantive fit and the study's relevant method specialization, then execution-year recency and the adopted venue order. Citation counts and search rank provide discovery leads.

W1 comprises NBER, CEPR and Becker Friedman Institute. W2 comprises IZA, IFS, World Bank Policy Research Working Papers, IMF Working Papers, and relevant official central-bank, university and research-institute series. Use SSRN and arXiv to discover and obtain manuscripts. Confirm a working paper's actual content, author expertise, identification, revisions and acceptance/publication record before its final placement.

For a cross-field question, search each field’s leading journals in sequence. Compare their results by field standing and the common research-question match. Apply the shared priority to selection, paper introductions, prior-research comparisons, design choices and writing.

## Reconcile the study and its editions

Keep working-paper first release and revisions, acceptance and forthcoming status, online-first date, issue publication year, and the latest manuscript revision as distinct source fields. Match explicitly linked DOI and working-paper identifiers, authors and titles through the existing source record. Confirm title variants and editions from their original records. Keep one scored row per work, with its edition history and links.

Use the latest formal publication information and available manuscript. Keep the first-release date and the date used for the current selection with their source. A publication-status change updates that study and the existing claims or uses affected by its changed edition. Reuse unchanged source bytes and completed calculations.

## Search crime, policing and criminal justice

Start with the [Jennifer Doleac Crime papers spreadsheet](https://docs.google.com/spreadsheets/d/1zyRB708QpsxG_8vNCRl7gv5FyrPE81w3mF_kMVJlHbY/edit) and the [Doleac Resources page](https://jenniferdoleac.com/resources/). Follow the [`doleac` procedure](source-discovery.md#discover-current-doleac-sources) to select tabs and retain dates.
Search official journals and working-paper series for later research. Use the adopted C0, C1 and C2 orders and search the adjacent fields relevant to the question.

## Read and hand forward the selected evidence

Read the selected study's abstract and the original model, identification, estimator and result passages through [paper reading](paper-reading.md). Follow determining tables, notes, proofs and appendices. Retain the edition, source and page hashes, and inspected locators. For an institutional claim, record the decision and effective dates, scope and binding authority beside the original passage. Preserve Crossref retrieval, OpenAlex forward/backward discovery and BM25 search of stored materials through their existing owners.

For each introduced study, carry title and authors, journal or WP series, publication status, first release and formal publication year, field priority, population/intervention/outcome, identification and estimator, main finding, concrete task match, and DOI or direct original URL. Present studies in the selected priority order. Provide these same fields and supporting passages to econ-design, econ-review and econ-writing; each owner uses the source for its requested result.

For a ranked shortlist, save the search coverage and candidate rows with canonical ID, edition, body locator and scores for the adopted axes. Use body passages on decisions, operations and exercises when those determine the ranking. Order by descending total score and ascending canonical ID for ties. Report the requested number and the passage that determined each selection.
