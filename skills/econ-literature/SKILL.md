---
name: econ-literature
description: Finds and screens economics literature, assesses novelty, checks citations against the cited text and institutional dates against the applicable rule, updates a research source index, and connects structural IO papers to their executable implementations. Use when users want prior studies, related work, a literature review or a citation check (先行研究, 文献).
---

# Economic literature

1. State the claim, institutional fact, method or prior finding to establish in the worksheet.
2. Reuse a determining passage first. Search the shared full-text index when the project has one; from the ERS root:

   ```bash
   pixi run --locked python harness/research_curation.py corpus-search --root /path/to/project --query "employment" --limit 20
   ```

   When existing indexed passages leave the determining claim open, search with `scripts/literature_search.py` ([L2](references/literature-methods.md#l2-search)) under ECONOMIST Economic priority and Requested work. Run independent searches concurrently under [TEAM](../../runtime/TEAM.md) and start dependent searches when their inputs and a slot are available. Previously read explanations and local knowledge lookup retain their existing owners.
3. Acquire the selected [original](references/source-discovery.md#acquire-a-selected-public-original), pin its edition and the actual passage, and read it. A hit returned by the index is a lead; the [corpus and passage procedures](references/source-discovery.md) govern what counts as evidence.
4. Record the edition, population, period and original locator on the [paper-reading sheet](references/paper-reading.md). Take quoted or translated evidence from the full page and its original location ([evidence extracts and source locations](references/paper-reading.md#evidence-extracts-and-source-locations)). For institutional facts, use the [date and authority procedure](references/search-priority.md#read-and-hand-forward-the-selected-evidence).
5. Judge and hand off through [L3–L6](references/literature-methods.md#l3-read). The search log retains zero, failed and open searches; the source record assigns a status: lead, acquired, read or adopted.

## Purposes and entry points

- A single citation or source question: steps 1–5 above with [L1–L6](references/literature-methods.md#l1-source-question).
- An unfamiliar field or broad research coverage: activate `literature_landscape` and carry issue IDs through the [landscape and monitor procedures](references/literature-methods.md#landscape-and-monitor-procedures) ([initial map and rounds](references/literature-methods.md#initial-map-and-successive-rounds)), `scripts/landscape.py` and the evidence contract.
- Explicitly requested tracking of new editions: activate `literature_monitor` and follow [official media monitoring](references/literature-methods.md#official-media-monitoring) with `scripts/literature_watch.py`.

<!-- BEGIN GENERATED MODES -->
## Registered operations

- `investigate`: Find and select source information that answers a research question or supplies evidence for a citation. For an unfamiliar field or several open issues use the landscape procedure; on explicit monitoring requests use the official-media procedure.
<!-- END GENERATED MODES -->

## First-time setup: full-text index across studies

To reuse acquired literature across studies, point each project's `curation.json` to the same private SQLite index. Register existing corpus records and local originals, for example:

```json
{
  "corpus_index": {
    "path": "/path/to/private/corpus-index.sqlite",
    "corpora": [{"path": "study-a/corpus/source_record.json", "research_id": "study-a"}],
    "files": [{"path": "/path/to/holdings", "research_id": "holdings"}]
  }
}
```

The index also takes registered `literature_audit[].source_records` and current reading documents in the curation configuration. Run these commands from the ERS root:

```bash
export ERS_CORPUS_INDEX=/path/to/private/corpus-index.sqlite
pixi run --locked python harness/research_curation.py corpus-index --root /path/to/project
pixi run --locked python harness/research_curation.py corpus-search --root /path/to/project --query "employment" --query "standard errors" --limit 20
```

`--index PATH` overrides the configured index path, which takes precedence over `ERS_CORPUS_INDEX` and the project default `.agents/state/corpus-index.sqlite`. Repeat `--research-id` to search selected studies. Searches return the registrations the current configuration names; add `--include-retained` to `corpus-search` to also return retained past versions, which carry `status: retained` and `evidence_allowed: false`. A registered original that is missing or changed since indexing is left out of current hits; `corpus-index` lists missing originals under `missing` and skips them. Keeping `ERS_CORPUS_INDEX` set lets the existing [corpus command](references/source-discovery.md#source-scope) reuse extracted pages as well. The index reuses pages when the original hash, extractor version, settings and extraction context match. Study-specific document IDs and editions remain attached to each source.

The index searches the full text of each page and the recorded propositions. Each hit returns the document ID, page, zero-based character range in the extracted text, extraction quality and matching proposition IDs. Read the indicated passage in the selected edition before adopting it as evidence; the [corpus and passage procedures](references/source-discovery.md) govern that decision.
