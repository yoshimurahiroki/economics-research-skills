# Literature procedure

Literature work serves a step of the [economist's procedure](../../../runtime/ECONOMIST.md): the closest existing answer for the question (step 2), the models and prior estimates for the mechanism (step 3), the designs and calls for the method (step 4), or a citation and an institutional fact. Work through the steps in order and fill each block in the worksheet; pair each worksheet claim with the passage that supports it.

Three rules hold throughout:

1. **Read the source passage.** A finding counts once its passage, table or equation has been read in the actual edition. A search result, abstract or unread citation is a lead.
2. **Claim type decides the evidence.** A definition needs the defining text; an event needs a dated record; a causal effect needs the identifying comparison; a frequency needs the sampling frame and denominator.
3. **Independent evidence.** Copies, syndication, shared datasets and circular citations count once.

## L1. Source question

Select the mode within `investigate` when the existing research-discovery condition applies. Record the purpose and reason, using the user's request rather than the number of keywords.

| Mode | Purpose and first operation |
| --- | --- |
| `targeted` | A single claim, citation, event date, definition or known source: reuse the determining passage and follow the existing L1–L6 sequence below. |
| `landscape` | Catch up on an unfamiliar literature, compare competing explanations, or cover several research issues: first establish the evidence contract and initial map. |
| `monitor` | The user asks to follow new publications or institutional revisions over time: establish the same contract and initial map, then record the requested update scope, frequency and period. Use [official media monitoring](#official-media-monitoring) on explicit request; resume the affected issue IDs when new evidence could change their answers. |

An explanation of an already read paper uses its reading sheet; a local concept lookup uses [knowledge retrieval](../../econ-knowledge/references/retrieval.md). Neither requires opening a map. Targeted work fills the following existing block:

```
Step served:          question / mechanism / method / citation / institution / data
Claim to establish:   <one sentence>
Claim type:           definition / event / causal effect / frequency / proposition / implementation
What would settle it: the passage, table, equation, code or record
```

### Evidence contract for landscape and monitor

Open or reuse the [exploration record](../../project-work/templates/exploration-record.md). Keep the exact request, purpose, decision, deadline, population, policy, jurisdiction and period, identifying variation, estimand and outcome. Record non-applicable dimensions explicitly. Use the existing issue tree, including its current leaves after updates. Choose the number of leaves by what can change the economic decision, not a fixed inquiry count. Include where the field's evidence is published and which original language the institution uses in the initial inquiry. Preserve each consequential request condition in at least one issue.

Keep `questions.tsv` under `work/lit/<topic>/` with the existing issue IDs. For example, the following rows describe a synthetic evaluation of an employment policy (the tab-separated fields are literal):

```tsv
issue_id	user_condition	estimand	required_evidence	status	passage_id	unresolved_reason
E3	Hourly workers covered by the 2019 reform; Employment LATE	Employment LATE	causal_effect;identification	open		Identifying comparison not read
E5	Hourly workers covered by the 2019 reform	Eligibility	institution_scope	open		Effective-date rule not read
```

Use the determining evidence type per issue: model equation/proof; identifying comparison and estimate/table (including standard errors); original legislation or administrative eligibility rule; statistical definition/table and denominator; dated official record; implementation and inputs. Finding that a paper or program exists does not settle its effect, scope or identifying assumptions. Read the actual edition, binding a passage ID to its document ID, raw hash/version and locator (page, table, equation, section). Retain the unresolved reason when evidence is missing or conflicting. The issue status is `open`, `partial` or `settled`. A settled issue has adopted evidence of the requested type, not merely a hit. Parent issues summarize their leaves.

Validate the linked `contract.json` and `questions.tsv` using `python3 harness/research_task.py literature work/lit/<topic>/contract.json`, or validate the contract with its exploration record using the existing `explore FILE` command. The contract records `mode`, `mode_reason`, `user_request`, `deadline`, conditions, planned/completed rounds, sources, passages, round reconciliation and stopping decision. Keep the exact population, policy, institution, identification variation, estimand and outcome values (or null when inapplicable) in `conditions` and carry applicable values into the issue rows. Separate multiple evidence types or passage IDs with `;` without spaces. A data-originated inquiry also records `finding_refs`, for example `[{"finding_id":"F-001","issue_id":"E3"}]`.

The matching contract just after a zero-result initial route (not a finding of no effect) is:

```json
{
  "task_id": "T1", "purpose": "broad_review", "known_field": false,
  "mode": "landscape", "mode_reason": "Compare estimated effects and statutory eligibility",
  "user_request": "Compare Employment LATE and eligibility for Hourly workers covered by the 2019 reform",
  "deadline": "2026-12-04", "conditions": {
    "population": "Hourly workers", "policy": "2019 reform", "institution": null,
    "identification_variation": null, "estimand": "Employment LATE", "outcome": null
  },
  "questions_file": "questions.tsv", "planned_rounds": 2, "completed_rounds": 0,
  "sources": [], "passages": [], "rounds": [{
    "round": 0, "planned_routes": ["index"],
    "route_results": [{"route_id": "index", "status": "zero", "candidate_ids": []}],
    "delegations": [], "source_states": {}, "unretrieved_ids": []
  }], "stop": null
}
```

When new evidence arrives, record `sources` entries with `source_id`, `issue_ids`, `url`, `source_type`, `evidence_role`, `status`, and `document_id`/`raw_sha256` for each acquired edition. Add a `passages` entry with `passage_id`, `source_id`, `locator` and `evidence_type` for each inspected passage; use its ID in the issue row. Use `unreachable_reason` and `alternate_urls` for an unreachable source. If `purpose` is `monitor`, include `monitor: {"scope": "...", "cadence": "..."}` (`unspecified` if no cadence was requested). At a stop record `reason`, `unresolved_issue_ids`, `rationale`, `additional_search_value` and `additional_search_cost`; qualitative value and cost comparisons are valid. `completed_rounds` counts synchronized rounds after the initial map, while `closed_rounds` in the validation result includes round 0. The checker validates the recorded evidence links; scientific judgments continue to use the inspected source and its economic applicability.

## L2. Search

Reuse known determining passages first. Retrieve the original source needed for the pending economic claim; expand the search when it can materially strengthen that claim. Select one source per sequential search. For `targeted`, continue one claim at a time. The commands also serve the routes selected for `landscape` and `monitor`:

```sh
python3 skills/econ-literature/scripts/literature_search.py search --query "minimum wage employment" \
    --query "minimum wage monopsony" --from 2010 --field labor --output work/lit/<topic>
python3 skills/econ-literature/scripts/literature_search.py search --query "minimum wage employment" --sources cinii,jstage --output work/lit/<topic>-ja
python3 skills/econ-literature/scripts/literature_search.py snowball --doi 10.1093/restud/rdad091 --field labor --output work/lit/<topic>-snowball
python3 skills/econ-literature/scripts/literature_search.py contexts --doi <DOI> --output work/lit/<topic>-contexts
```

| Source | What it adds |
| --- | --- |
| `journals` | Crossref searches the top five, the `--field` journals and NBER: leading publications surface first |
| `crossref` | general journal and working-paper metadata, reference lists |
| `openalex` | broad index with abstracts, open-access links and citation graph (`OPENALEX_API_KEY` when the shared quota is used up) |
| `semanticscholar` | relevance search, forward citations and citation contexts (`SEMANTIC_SCHOLAR_API_KEY` for a higher rate limit) |
| `arxiv` | econ.EM, econ.GN, econ.TH, q-fin.EC and stat.ME preprints |
| `cinii`, `jstage` | Japanese journals, bulletins and discussion papers |

Each run writes `ranked.md` (tier, year, title, authors, venue, citations, relevance, sources, link), `works.json` and every raw response under `raw/`. Then:

1. Select the source most directly resolving the pending theorem, institution or estimate; reuse the user's holdings and connected libraries when they contain it.
2. Use backward or forward citation search (`snowball`) or citation contexts (`contexts`) to settle a consequential gap in that claim.
3. Stop when the original passages establish the result or further leads repeat the same evidence. Follow ECONOMIST Economic priority when a further search can change the result; record the query and result count when a search yields zero.

```
Queries and results:   <query: merged n, top tiers>
Candidates:            <author year, venue, the claim it resolves and its determining evidence>
```

### Initial map and successive rounds

Round 0 locates the field before following individual studies. Ask where knowledge is published, which institutions and terminology matter, and which research designs or results are foundational. Return four sets, retaining the source of each candidate:

- Terms: original wording, translations, abbreviations, prior names, JEL, jurisdiction, applicable dates and original locator.
- Researchers: names, affiliations, ORCID or OpenAlex IDs where established, representative study IDs. A name alone does not resolve identity.
- Venues: field journals, university discussion papers, central banks, government agencies, legislation and official statistical series, language, source type and retrieval check date/status.
- Studies: study ID, title, author/year, original or openly available URL, edition/document ID and hash when acquired. Distinguish a working-paper edition from its publication and count independent research separately from editions or republished data.

Use the [language and venue plan](search-priority.md#map-languages-and-primary-venues) and [unknown-term retrieval](../../econ-knowledge/references/retrieval.md#unknown-terms-and-local-institutions). A map is a read-only projection (`scripts/landscape.py`) linking these four sets and their edges to the current issue IDs and the existing corpus. Do not replace the source record or assert a source's existence from the map alone. Collect and record source links even when the body is inaccessible. The parent stores the map and search ledger in `work/lit/<topic>/`; original files go in `data/`. Keep provisional mechanisms/notes separate from unchanged original text and adopted findings.

A minimal map input (a synthetic term candidate, not a verified definition) looks like this; replace the example URL with the discovered source:

```json
{
  "task_id": "T1", "issue_ids": ["E3"],
  "terms": [{"term_id": "t1", "issue_ids": ["E3"],
    "original": "最低賃金", "translation": "minimum wage", "translation_language": "en",
    "language": "ja", "jurisdiction": "JP", "period": "2024", "jel": ["J38"],
    "aliases": [{"text": "地域別最低賃金", "language": "ja", "kind": "official"}],
    "source_locator": {"url": "https://example.org/min-wage"}}],
  "researchers": [], "venues": [], "studies": [], "edges": [],
  "scope_languages": [{"language": "ja", "reason": "Japanese statutory wage", "evidence_id": "t1"}]
}
```

Use the actual issue IDs in `questions.tsv`. Supply the existing `source_record.json` to resolve acquired documents and their editions; link each version to its study by the corpus `paper_id`, using the document ID and `raw_sha256` for the exact edition. Supply the adopted source-record hash with `--record-sha256`; omit both corpus arguments for discovery-only maps. Without a corpus, map hits remain candidates. Produce JSON or Markdown without writing to the original record:

```sh
python3 skills/econ-literature/scripts/landscape.py work/lit/<topic>/map-input.json \
    --questions work/lit/<topic>/questions.tsv --source-record data/<corpus>/source_record.json \
    --record-sha256 <adopted-record-hash> \
    > work/lit/<topic>/landscape.json
python3 skills/econ-literature/scripts/landscape.py work/lit/<topic>/map-input.json \
    --questions work/lit/<topic>/questions.tsv --source-record data/<corpus>/source_record.json \
    --record-sha256 <adopted-record-hash> \
    --format markdown > work/lit/<topic>/landscape.md
```

The projection returns the four sets, relationships, observed source distribution, `language_plan` with its evidence IDs and `next_queries` with `derived_from`. Retain the origin and jurisdiction when searching native synonyms instead of merging translations of different institutions.

For each successive round:

1. Record the unresolved issue IDs, required evidence types, planned routes, queries (including language and term ID from which a search is derived), responsible retriever, planned work and cost. Begin with ordinary searches. If a type is missing, deepen that route: citations for identification or models, official domains for institutions or statistics, existing implementations for replication. A total with many hits can still lack the required type. Compare time and likely improvement to select the next route.
2. Use the existing [TEAM roles](../../../runtime/TEAM.md) sequentially. Give the retriever issue IDs, query and media scope. Return candidates and original URLs, with search JSON (query, route, all hits including empty results, and searched/failed/not searched status). On return identify terms, authors, venues and studies from metadata, marked unconfirmed until inspected. The retriever does not write originals, summarize unseen bodies, register editions or adopt evidence. Where delegation is unavailable, the parent executes the same route and records the same results.
3. The parent records the actual route, result count and candidate IDs, acquires originals through the existing [acquisition procedure](source-discovery.md), checks edition and reads passages. Record each source as candidate, acquired, read/verified, adopted or unreachable. Preserve `evidence_role` (for example `original_estimate`, `official_definition`, `measurement`, `model`, `implementation`, `secondary` or `reproduction`) and `source_type` (for example `working_paper`, `journal_article`, `legislation`, `official_statistics` or `abstract`); record interests and shared evidence where relevant. An unread candidate, an abstract or a secondary overview is not an adopted primary source.
4. Reconcile planned and actual routes and every delegate's completion, including failures, before closing a round. Preserve the IDs of unread/unacquired material and the gap it leaves. For an access failure, retain the URL, reason, permitted alternative URLs attempted and issue IDs; distinguish a failed fetch from no results. Try an authorized open edition or user-held copy while retaining its distinct version. Do not assert the absent passage from the metadata. Record empty, failed and unsearched routes separately.
5. Update the issue tree, passage coverage and the media/language/source-type counts. Record budget (planned and completed rounds, time/deadline and actual costs), unresolved issues and next route. At round 0 budget for at least one consequential follow-up when it has value; one to four rounds is an example, not a universal minimum/maximum. Reassess after each round against the economic decision, not candidate counts alone.

Stop after synchronization when the evidence settles the issue(s), when remaining answers cannot change the decision, when the marginal value falls below the cost, when access prevents further useful authorized search, or when a deadline/budget is reached. State the actual reason, coverage and unresolved issues; an unreachable source, exhausted budget or zero-result search is not evidence fulfillment. For `monitor`, report the current round's coverage and keep the requested next update separate from the current decision; recording a cadence does not create a scheduled job. Generate explanations after adoption, using only the determining passages for resolved claims.

### Search events and round comparison

Keep `search_events.jsonl` in the research output directory; `landscape.py` owns its validation, append and projection. The existing ranked table is a view of selected, merged bibliographic candidates, not the search history. Save each provider response under `raw/` and reference its SHA-256 in the event. Keep the raw response even when an index fails or returns no results. Do not discard a hit because it fell below the display limit, is a repeated edition, is unrelated to the inquiry or has incomplete metadata. The request's retrieval bounds (source, date, result cap) still delimit the responses that were actually obtained.

Give all index calls, retrievers and the parent's manual search the same event fields:

| Field | Meaning |
| --- | --- |
| `event_id`, `task_id`, `issue_id` | Unique search attempt and the existing research/issue IDs |
| `route_id`, `round`, `hypothesis_id`, `language` | Search method, round (0 is the initial map), competing explanation, search language |
| `query`, `actor`, `time`, `derived_from` | Actual query, responsible searcher, timestamp and predecessor event IDs |
| `status`, `hits`, `response_hash` | Outcome, unabridged returned candidate list, digest referring to the stored response |
| `known` | Round-start sets: `study_ids`, `author_ids`, `term_ids` |

Use `found` for returned hits, `zero` for a successful empty response, `error` for a failed search (retaining any partial hits), and `not_searched` for a planned route that was not executed. The last status carries neither hits nor a response hash. Return all candidates as JSON with the searched language and original URLs. Use null for unresolved study or edition IDs; do not infer a common study from a title or URL. Keep original bibliographic metadata and distinguish the index identifier of a candidate edition from a corpus document ID verified against the original. A study may have multiple edition IDs; use the existing paper ID once the relationship is established.

Freeze the three known sets before beginning a round (include the parent's previous discoveries). Give identical copies to sequential searchers on comparable routes. Missing start-set information differs from a known empty set. Preserve derived-from references rather than representing second-hand results as independent observations. Compare only within the same task, issue, hypothesis, round, language and start-set. For each route retain the number of distinct identified studies/authors/terms, the number present at round start, their ratio, new terms, unresolved candidates, and the intersection between routes. An empty denominator is undefined. Use 0.70 as a configurable reference for the known proportion; this is not a statistical test, evidence of no effect or an automatic stopping rule. The value of further evidence for the decision, including unresolved identification and institutional scope, still governs the stop.

Project the journal and planned routes to locate unsearched work and errors. Reference its event IDs in the existing exploration record's round/delegation rows; do not copy the search ledger into the issue tree. Reconcile the ledger's found/zero/error/not_searched with the L1 contract's searched/zero/failed/unsearched, respectively (pending remains a contract state before completion). A route's candidate_ids in the contract refer to registered source candidates, not raw hit positions. Retain error/unsearched reasons and the state of any partial candidates when updating the contract. Keep edges and retrieval attempts keyed to the originating search event and study/edition where known. Use normalized URLs as supplementary join evidence; a shared URL does not establish a common edition. Retain earlier failed fetches as well as the last attempt, and distinguish indexed, acquired, inspected and adopted evidence.

To ingest the actual JSON returned by a retriever or by a manual search, save one event object or an array of event objects and append that file without retyping candidate titles. For example (synthetic index results):

```json
[
  {
    "task_id": "T1", "issue_id": "E3", "route_id": "official",
    "round": 1, "hypothesis_id": "H1", "language": "en",
    "query": "wage floor eligibility", "actor": "retriever",
    "status": "found",
    "known": {"study_ids":["study-a"],"author_ids":["A123"],"term_ids":["term-min-wage"]},
    "hits": [{"title":"Wage floor eligibility rule","url":"https://example.org/rule",
              "study_id":null,"edition_id":null,"author_ids":[],"term_ids":[]}],
    "derived_from": []
  }
]
```

`events-add` supplies missing event IDs, times and the hash/path of the unmodified returned JSON (except for an unsearched event). The parent and the retriever use the same form. For planned routes use JSON or JSONL objects with `task_id`, `issue_id`, `route_id`, `round`, `hypothesis_id`, `language` and, when specified, `query` and `known` matching the event. For existing acquisition receipts supply JSON or JSONL records with `fetch_id`, `event_id`, `status`, edition/candidate ID if known, URL and optional raw hash. The projection joins those receipts without modifying the retrieval records.

```sh
python3 skills/econ-literature/scripts/landscape.py events-add work/lit/<topic> retriever-return.json
python3 skills/econ-literature/scripts/landscape.py events-project work/lit/<topic> \
    --planned planned-routes.json --fetches fetch-receipts.json --threshold 0.7 \
    > work/lit/<topic>/search-projection.json
```

The projection includes the original `events`, per-route `routes`, `comparisons`, `planned_states`, `next_candidates`, `edges`, per-hit fetch `histories` and `unmatched_fetches`. Its `identity_aliases` and `identity_conflicts` show when an explicit OpenAlex work identifier and an associated DOI or registered edition pair reconcile previously separate candidates, and when inconsistent identifiers prevent reconciliation. The original event IDs and hit rows remain unchanged. If a fetch URL identifies multiple candidate editions, resolve the edition before attaching its acquisition status.

For a research-specific route, pass the IDs and frozen sets explicitly (the same flags apply to `snowball`, `contexts`, `lookup`, `author`, `neighbors` and `links`). Existing targeted calls remain valid without these flags; their missing comparison information is not a measured empty set. Use a common `--event-dir` when each route has a separate `--output` directory for its ranked table and raw responses. The event-referenced responses are also retained under the common ledger directory.

```sh
python3 skills/econ-literature/scripts/literature_search.py search --query "minimum wage employment" \
    --sources openalex --field labor --task-id T1 --issue-id E3 --route-id index \
    --hypothesis-id H1 --language en --round 1 --actor parent \
    --known work/lit/<topic>/round1-known.json --output work/lit/<topic>
```

`round1-known.json` can contain `{"study_ids":["study-a"],"author_ids":["A123"],"term_ids":["term-min-wage"]}`. Supply repeatable `--derived-from EVENT_ID` for dependent searches. An optional `--identities` JSON object maps index keys such as `doi:10.1234/wp.1` or `openalex:W123` to established `{"study_id":"study-a","edition_id":"dp-1"}`; apply the same mapping on each comparable route. Only enter reconciled identities, with working-paper and journal edition IDs distinct. Without such a mapping, index identifiers are discovery identifiers, not a verified cross-edition match.

### Resolve a seed and follow its relations

Use the existing search command's bibliographic records, raw responses and ranking for the seed and subsequent candidates.

- Resolve a DOI or an OpenAlex work ID directly. For a title, search the full title first, retry with a distinctive substring when necessary, and retain all returned candidates. Verify the title, authors, year, affiliation and edition before identifying the intended study. Ranking and partial-title similarity do not determine identity.
- Resolve authors with ORCID or an OpenAlex author ID. For a name search, compare affiliation, representative papers and IDs before following the works of one person. Apply the requested publication years and topical criteria. Use repeatable `--jel CODE` and `--topic TEXT` as search terms in OpenAlex (field selection continues to govern economic journal ranking). The index does not establish a JEL classification; verify the actual classification from the source.
- Follow the same issue (journal, volume, issue) and adjacent discussion-paper series numbers when relevant. Distinguish these relations and associated datasets from backward references, forward citations and author-work relations.
- For a policy document, legislation, dataset or replication repository, record the link in the inspected source, its page/section or other locator, target URL, parent study and child ID. Classify the edge by the relation (policy, data, implementation, law, citation, etc.); being linked does not establish that the child is determining evidence.

Examples (synthetic identifiers; replace them with the actual seed or author and add the round metadata above):

```sh
python3 skills/econ-literature/scripts/literature_search.py lookup 10.1234/wp.1 --output work/lit/<topic>
python3 skills/econ-literature/scripts/literature_search.py lookup W123 --output work/lit/<topic>
python3 skills/econ-literature/scripts/literature_search.py lookup "Identification of wage-floor effects" \
    --author "A. Sato" --year 2025 --affiliation "Example University" --output work/lit/<topic>
python3 skills/econ-literature/scripts/literature_search.py author A123 --from 2020 --to 2026 \
    --topic "minimum wage" --field labor --output work/lit/<topic>
python3 skills/econ-literature/scripts/literature_search.py neighbors --parent-study-id study-a \
    --issn 1234-5678 --volume 10 --issue 2 --output work/lit/<topic>
python3 skills/econ-literature/scripts/literature_search.py neighbors --parent-study-id study-a \
    --series "Example University Discussion Paper" --number 25 --output work/lit/<topic>
```

New publications can be indexed before their reference lists or citations are indexed. A zero from a successful citation API describes that index at that time, not necessarily the publication. When the references are empty, read the bibliography in the exact publication edition. Preserve the raw reference string and page/locator, bibliographic match status and candidate identifiers (or null), original edition/hash, and the index event that returned zero. Append these discoveries as a separate search event, with backward-reference edges; do not replace or relabel the index's zero. For each edge retain its `event_id`, `parent_study_id`, `child_id`, `relation`, `source_locator` and `raw_hash` so that the candidate can be traced back to the index response or original passage. Seek the original child through the acquisition procedure before using it as evidence.

For a manual reference or related-material link, use the same journal and preserve the locator from the acquired original. An input JSON array contains rows such as:

```json
[
  {
    "relation": "reference",
    "source_locator": {"document_id": "dp-1", "raw_sha256": "<original SHA-256>", "page": 18},
    "raw_text": "A. Sato (2024), Regional wage floors and employment.",
    "title": "Regional wage floors and employment",
    "url": "https://example.org/study",
    "study_id": null,
    "edition_id": null
  }
]
```

Use `links --parent-study-id study-a --input references.json --index-event-id EVENT_ID --publication-date YYYY-MM-DD --output work/lit/<topic>` for a reference-list follow-up to a zero index response (`EVENT_ID` is that recorded zero). For other linked material omit the index-event argument and choose its typed relation, such as `policy`, `data`, `implementation` or `law`. The original locator belongs to the parent edition; it does not assert that the target was accessed.

### Official media monitoring

Use a watchlist to follow publications and institutional revisions for an existing research question. Reuse its `contract.json`, `questions.tsv` and projected `landscape.json`. A feed carries discovery metadata, not inspected original passages. Use a Python environment with the RSS/Atom parser (`feedparser`) specified in the existing [equity source requirements](../../econ-data/scripts/requirements-equity.txt); the watchlist reuses that parser. If the selected environment does not yet contain it, install the existing pin from that file (currently `python -m pip install feedparser==6.0.14`); the rest of the equity libraries are not required for monitoring.

#### Select and register

1. Select official field journals, discussion-paper and working-paper series, central bank publications, statistical releases and relevant researchers' publication pages by their ability to change the answer to an issue. For a known field without a map, establish the initial map using its principal publishers and institutions; for an unfamiliar field, run round 0 before selecting the monitoring sources.
2. Identify the official URL and the map node(s) behind each proposed subscription. Retain the existing issue IDs, field, language and series. Obtain approval for the sources; an approval file contains only the selected public source pages, not all the URLs a search returned. An `author_id` refers to the map's `researcher_id`, not an unverified name or an index's identifier.
3. Register the approved sources through `literature_watch.py`. Verify direct RSS/Atom feeds or the alternate feed metadata advertised by the official page. Fetch and parse the feed to verify its format. Retain the page and feed discovery evidence and acquisition receipts using the existing [public acquisition procedure](source-discovery.md). A plausible path such as `/rss.xml` is not evidence: do not guess feed URLs or register an aggregator as an official publisher. A redirect or a relative link is evaluated from the retrieved official page. An optional `feed_url` selects a feed actually advertised by that page. Without that selection, try the advertised feeds in document order and register the first verified feed; retain the discovered alternatives. To monitor another feed, approve a distinct series.

Example approval file `watch-approved.json` (synthetic URLs and map IDs; use the actual projected map and approved official pages):

```json
[
  {
    "venue_id": "v-labor",
    "official_url": "https://example.org/labor-discussion-papers",
    "series": "Labor Discussion Papers",
    "field": "labor",
    "language": "en"
  },
  {
    "author_id": "r-ito",
    "official_url": "https://example.org/ito/publications",
    "series": "Publications on employment policy",
    "field": "labor",
    "language": "ja"
  }
]
```

The `official_url` of a venue must match the venue URL in the projected map. For an author-only subscription supply their explicitly approved official URL. Either or both IDs may be supplied; use the issue links of the approved nodes. For distinct series or languages, identify each approved source separately.

```sh
python3 skills/econ-literature/scripts/literature_watch.py register work/lit/wage-policy \
    --map work/lit/wage-policy/landscape.json \
    --approved work/lit/wage-policy/watch-approved.json
```

The registration owner writes `watch.tsv` under the research directory. The following are its subscription fields (the final column contains JSON discovery evidence):

```tsv
source_id	task_id	venue_id	author_id	series	field	language	official_url	feed_url	issue_ids	status	checked_at	cursor	discovery
```

| Registration status | Meaning |
| --- | --- |
| `ready` | A verified RSS/Atom source is available for checking. |
| `undiscovered` | The inspected page did not identify a usable feed; absence of an advertised feed is not proof that the publisher has no feed. |
| `unsupported` | The retrieved source is not a supported feed or discovery page. |
| `failed` | Acquisition or feed parsing failed. Retain the reason and attempt references; try again through explicit registration when useful. |
| `paused` | Checking has been suspended by an explicit operation. |

Registration is not the first literature check and does not establish that an article has been read. An unavailable feed does not preclude checking the official publication page through the ordinary L2/L3 route. Use the registered source ID to suspend or resume checks; resumption does not erase its prior success:

```sh
python3 skills/econ-literature/scripts/literature_watch.py pause work/lit/wage-policy SOURCE_ID
python3 skills/econ-literature/scripts/literature_watch.py resume work/lit/wage-policy SOURCE_ID
```

#### Check new publications and revisions

Run only for the requested update and supply its `as_of` calendar date explicitly. Do not create a periodic job. The date bounds the selection from today's retrieved feed, not a reconstruction of what the publisher's feed contained on that historical date. Keep actual `checked_at` and the requested date separate.

```sh
python3 skills/econ-literature/scripts/literature_watch.py check work/lit/wage-policy \
    --map work/lit/wage-policy/landscape.json --as-of 2026-11-26
# Explicitly reselect a wider date window, without erasing earlier reports.
python3 skills/econ-literature/scripts/literature_watch.py check work/lit/wage-policy \
    --map work/lit/wage-policy/landscape.json --as-of 2026-11-26 --days 30 --fresh --limit 20
```

The first successful check selects the preceding 14 days through `as_of` by default; on later successful checks compare the items with the previous successful observation. A newly observed item can have an older publication date, for example when a journal adds a previously issued article to its feed. An item already observed can change, for example when a discussion paper corrects its table of estimates or its institutional scope. Retain the feed's publication and revision dates separately, the item ID, original feed identifiers, DOI and declared edition when present, and its content hash. Do not treat a working paper and a journal version as the same verified edition from a shared title. `--fresh` reselects items within the specified date window without deleting the seen ledger or prior results.

The check preserves every returned item, including exact repeats (marked `duplicate`, counted once) and records without DOI, GUID or link (identified by their content hash for repeat detection, not for edition matching). The same identity and edition with conflicting content in one response is recorded as an `identity_conflict`; retain the items, mark the source check failed, and keep its success cursor. Use its per-item status to distinguish the following observations:

| Item status | Meaning |
| --- | --- |
| `new` | Newly observed item selected by the check, or an item selected again through the explicit fresh window. |
| `updated` | A previously observed identity with changed metadata or content. |
| `seen` | Same previously observed identity and content. Being seen is not a reading observation. |
| `outside_window` | An item dated before the specified initial or fresh window. |
| `undated` | Date metadata does not establish selection within the window. |
| `future` | Date metadata is beyond the requested observation boundary. |

Inspect the result for each registered source; `new`, `updated` and `new_and_updated` distinguish the selected observations, and `zero` means a successful check with no selected items. A zero does not mean the source has no publications. Use the returned count (zero for an empty feed, null when not retrieved), latest dated item and last publication date to distinguish an old latest item from an empty feed. A revision-only date does not establish a publication date. `failed`, `paused`, `undiscovered` and `unsupported` are not zeros. A failed attempt retains the last successful cursor and previously seen identities, so a later successful attempt compares against the same baseline. Keep dates nondecreasing; several checks on the same calendar date are separate runs.

#### Report and return to the question

The run writes `watch/<run_id>.json` (all sources and all returned items), `watch/<run_id>.md` (human-readable report), and `watch/<run_id>.leads.tsv` (candidate table). Preserve the result hash, unique run ID, preceding run ID, requested date, actual check time, acquisition receipts and each source's prior/success cursor. The run history is the success-state record; `watch.tsv` projects its cursor. A new check cannot overwrite the preceding result on the same day. Retrieve raw bytes and attempt history through the L3 owner, rather than treating the watchlist as a corpus.

For the human-readable result, show the field, series, original title/date/URL, and a short quotation from the feed's original description or abstract where present. Label it as a feed quotation rather than a summary or a conclusion of the paper. Reports with more than the display limit refer to the all-item JSON for the remainder. Show a successful zero-result source's latest publication, if known; report failures and suspensions separately. For example, a synthetic run can yield:

- Labor Discussion Papers: one new item dated 2026-11-25, one revised paper. "Wage Floors and Local Employment" (feed quotation: "We estimate the employment response using regional policy changes."). Inspect the exact new or revised edition before using the identification design or estimates.
- Example Central Bank series: zero new or revised items, latest publication 2026-10-08.
- Example Journal: check failed, previous successful cursor retained.

The candidate table links studies, terms, authors and venues to the existing issue IDs. Keep the candidate kind, candidate identifier or observed label, `issue_id`, `evidence_count` and supporting item IDs. Use supplied author names, source titles and subject tags; lexical novelty is a search lead, not verified author or venue identity. A registered study or edition match helps find the existing reading sheet and evidence; it does not establish that the latest revision agrees with it. Count repeated mentions as re-search leads, not independent estimates or findings. For instance, a novel term used in two new labor papers may suggest a measurement change worth investigating for E3; a revised wage-floor paper may require rereading the determining estimate and standard error.

Select follow-up by its expected contribution to the economic decision. Carry item/run references to the existing issue and search-event route, verify the study, author or venue with original evidence, acquire the exact edition using the public acquisition/corpus procedure, and proceed to L3–L4. Reopen a settled issue if the verified revision changes the supporting passage, identifying assumption or population. Do not automatically adopt an unread candidate, modify the map or add its publisher to the subscription list; consider a new subscription only through the approval and registration procedure above.

## L3. Read

Complete the [paper-reading sheet](paper-reading.md) and the applicable method checklist for each selected source: [empirical](read-empirical.md), [theory](read-theory.md) or [structural](read-structural.md).
Use the edition and original locators recorded in the sheet to state which L1 claim the finding establishes and how it does so.

## L4. Judge

Fill:

```
Claim settled?          yes / partly / no
Supporting sources:     <list>
Conflicting sources:    <list>, resolved at <the passage, measurement or model difference that separates them>
Remaining gap:          <the unread passage or missing evidence and how to reach it>
```

Rules:

- Settle conflicts at the determining passage, measurement or model implication; a majority of papers settles nothing.
- An organization's statement establishes what it said; its effects and quality need the underlying observations.
- Institutional dates: announcement, effective and implementation dates are different events; use the date of the event claimed.

## L5. Purpose-specific rules

**Novelty.** Write the closest existing answer, the question it leaves open and how the proposed study answers it: a new mechanism, estimand, measurement, variation, population or decision margin, each judged by the prediction or magnitude it changes. When a found paper already answers the question, narrow or replace the question in step D2 of the [design procedure](../../econ-design/references/workflow.md).

**Prior estimates for a model.** Record the parameter, its estimate and interval, population, period and identifying variation; these give the parameter ranges for simulation.

**Methods and replication.** Follow the decision quantity through the paper's equation, identified population, implementation and reported result; consult the replication code when its sample, weights or defaults determine the number. Evidence on a historical effect and evidence on the response to a new policy are recorded separately.

**Structural methods.** Consult the parameter's normalization, the variation or moments that identify it, timing and information, the equilibrium concept and the argument for policy invariance; match the estimator to its implementation: BLP to share inversion and GMM moments, NFXP to the solved likelihood, CCP to its inversion and first stage, MPEC to the equilibrium constraints. Record function, version and inputs for econ-data.

**Numerical acceleration.** Consult the approximation, training design, parameter region, the exact reference solver and the full computing boundary of the reported comparison; record the code commit and license.

**Citations.** Compare the claim with the supporting passage in the cited version and record the version identifier.

**Interviews.** Ask the actor with direct knowledge for concrete episodes, alternatives, constraints and sequences before testing an explanation; probe cases where the prediction failed; corroborate factual claims with records.

**Data discovery.** Match a statistical series by definition, unit, geography, period and release (`research_sources.py indicators`, `series`) and provide source, observation unit, measures, period and keys to the [data procedure](../../econ-data/references/workflow.md). Corpus traversal and verified passages use the [source discovery](source-discovery.md) tools.

## L6. Hand-off

Copy the settled claims with their passages into the worksheet section they serve (2, 3 or 4) and name the remaining gap. Originals, extracted text and reading notes stay in the user's private records.
