---
name: econ-literature
description: Find literature, assess novelty, check citations against the cited text or institutional dates against the applicable rule, and update a requested research source index. Connect structural IO identification and estimation papers to their executable implementations.
---

# Economic literature

1. State the claim, institutional fact, method or prior finding to establish in the worksheet.
2. Select the [search purpose](references/literature-methods.md#l1-source-question): `targeted` for a single source question, `landscape` for an unfamiliar field or broad research coverage, and `monitor` for explicitly requested continuing discovery. Reuse a determining passage first. Search sequentially with `scripts/literature_search.py` under ECONOMIST Economic priority and Requested work. Previously read explanations and local knowledge lookup retain their existing owners.
3. Record the edition, population, period and original locator on the [paper-reading sheet](references/paper-reading.md). For institutional facts, use the [date and authority procedure](references/search-priority.md#read-and-hand-forward-the-selected-evidence).


For broad discovery, activate `literature_landscape` and carry issue IDs through the [initial map and rounds](references/literature-methods.md#initial-map-and-successive-rounds), `scripts/landscape.py` and evidence contract. When the request explicitly asks to track new editions, activate `literature_monitor` and follow [official media monitoring](references/literature-methods.md#official-media-monitoring) with `scripts/literature_watch.py`. For a single citation use the original targeted path. Acquire the selected [original](references/source-discovery.md#acquire-a-selected-public-original), pin its edition and actual passage, and use [evidence extracts and source locations](references/paper-reading.md#evidence-extracts-and-source-locations) for quoted or translated evidence. The search log retains zero, failed and open searches; the source record assigns a status: lead, acquired, read or adopted.

<!-- BEGIN GENERATED MODES -->
## Registered operations

- `investigate`: Find and select source information that answers a research question or supplies evidence for a citation. For an unfamiliar field or several open issues use the landscape procedure; on explicit monitoring requests use the official-media procedure.
<!-- END GENERATED MODES -->
