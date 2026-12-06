# Paper-reading sheet

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-literature/references/paper-reading.md SECTION` (its number or title).

- Evidence extracts and source locations
- Audience-specific explanation and teaching material
- Search appendix and handoff
<!-- END GENERATED CONTENTS -->

Fill this sheet for each paper read for a task. Read the introduction, the conclusion and the section structure first, then follow each part to the section, equation, table, figure or proof that establishes it; use the abstract for orientation. Then complete the checklist for the paper's method: [empirical](read-empirical.md), [theory](read-theory.md) or [structural](read-structural.md), combining them when the paper uses several.

For a paper in the exemplar library, get the hash-based `DOC_ID` from `python3 skills/econ-writing/scripts/exemplars.py list`. `skills/econ-writing/scripts/exemplars.py passages --doc DOC_ID --query 'outcome label' --query 'identification term'` returns bounded paragraph units with saved unit IDs, and `--unit N` rereads one; use them to find where a result sits. A paragraph unit cuts at its boundary and can drop a condition that continues across a page. Take a quotation, a number or a condition from the full page and its original location instead: `skills/econ-literature/scripts/research_sources.py passage` and `quote-candidates` under [evidence extracts and source locations](#evidence-extracts-and-source-locations), or `skills/econ-writing/scripts/exemplars.py layout DOC_ID --page N` for the page as printed.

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
Open dependencies:     cited result or code still needed for the task, and why
```

Rules:

- Explain the main text through its economic question, main analysis and results.
- Estimates are interpreted with their population, sample, outcome, comparison, and estimator; propositions with their domain, quantifiers and proof.
- Implementation work also reads the authors' code or the official API that the paper uses.
- One study keeps one identity across its working-paper and published editions; differences between editions are recorded.
- Originals, extracted text and notes stay in the user's private records.

Provide the filled sheet to the step that asked for it: design (econ-design), calculation (econ-data), assessment (econ-review) or writing (econ-writing, which also explains papers in five points).

## Evidence extracts and source locations

For a multi-paper investigation, retain the filled sheets in the existing corpus and its `reading_observations`. Use the corpus proposition IDs (`document_id:proposition_id`) and the worksheet issue IDs; the same proposition and source-page IDs are available to `research_evidence.literature_bindings`, the argument graph and paragraph source catalog. A document is one edition, and its `paper_id` identifies the study across editions. Keep a copy of the adopted `source_record.json` hash. A ranked title, abstract, search result or acquisition receipt records discovery or acquisition; a verified passage and reading require inspection of the corresponding original.

Locate candidate offsets for transcriptions with variant spacing, line breaks or Unicode composition:

```sh
python3 skills/econ-literature/scripts/research_sources.py quote-candidates \
  --record work/lit/wages/corpus/source_record.json --sha256 RECORD_SHA256 \
  --document dp-2024 --page 1 --text 'Employment ATT = −2.6 percentage points'
```

Candidate matching uses NFC and collapsed whitespace; it preserves case, compatibility distinctions, minus signs and numeric symbols. Select one returned interval after inspecting the original page; repeated matches remain separate. Keep the returned raw quote, `[start,end)` character offsets within the original extracted page, edition and hashes. `passage` and previously saved page offsets keep their existing meaning. Retain every leading minus sign, exponent, unit, interval endpoint and the entire delimited equation. For a table, copy the row and note its column, treatment group, estimator and unit; cite the table or equation number from the registered proposition. A reproducible match verifies source location and literal characters. The researcher establishes the empirical interpretation.

For the report, enter `extracts` as an array. An example shape (symbolic IDs and hashes; copy the actual returned values):

```json
{
  "extracts": [{
    "extract_id": "X-wages", "issue_id": "I-employment", "claim_id": "dp-2024:att",
    "fragments": [{
      "passage_id": "P-att", "document_id": "dp-2024", "version": "DP-2024",
      "raw_sha256": "ORIGINAL_SHA256", "page": 1, "start": 94, "end": 116,
      "quote": "−2.6 percentage points", "language": "en", "table": "2"
    }],
    "translations": [{"original_passage_id": "P-att", "translator": "researcher",
      "language": "fr", "text": "−2,6 points de pourcentage"}],
    "annotation": "The treated-prefecture ATT is relevant to the proposed design."
  }],
  "stop_reason": "The local-effect comparison resolves the stated issue.",
  "priority_document_ids": ["dp-2024"]
}
```

- A fragment must lie in the registered proposition evidence. The report reopens the original and stored page, checks the original, page and quote hashes, and derives the displayed quote, context and locators. Supplied `source_id`, `text_sha256`, `quote_sha256` and `quote` must match. The registered section, table, figure or equation label is retained; the researcher supplies any supplementary exhibit labels.
- For a discontinuous excerpt, list its original fragments in physical page and column order. Every gap is displayed with an ellipsis and its page/offset endpoints. Supply `omission_judgment` explaining how the intended claim remains intact after omitting a condition, qualification, intervening text or negation. Read the preceding and following context; scientific judgment remains with the researcher. The quotation and the researcher's annotation are separate fields.
- Record each translation against `original_passage_id` with `translator`, `language` and `text`. Language tags and `direction` (`ltr` or `rtl`; defaults from language) accompany the original and translation in the JSON and static report. Exact-match status applies to the original quotation; the translation receives a separate semantic review. Inspect the original and translated estimate, unit, comparison, signs, assumptions and notation before adoption.

## Audience-specific explanation and teaching material

When asked to explain one or more adopted studies at different levels, use the same selected corpus and evidence extracts with the existing [explanation](../../econ-writing/references/explain.md) and writing workflow. First inspect and select the relevant original passages. `digest.study_ids` lists the selected study IDs; `digest.levels` has these keys, each with a `sections` object and `exercises` array:

| Level | Required section keys | Content |
|---|---|---|
| `undergraduate` | `intuition`, `choice` | Present the outcome and the economic actor's choice or mechanism; label the observed outcome and the estimated policy effect separately. |
| `graduate` | `model`, `identification` | The economic model, parameter or comparison, source of variation and conditions for identification. |
| `reviewer` | `estimand`, `assumptions`, `falsification`, `unresolved` | Estimand, sample and period, identifying conditions, tests or counterevidence and open questions. |

Supply the prose through the normal writing workflow. Each section is an array of single complete sentences (or an equation) carrying `sentence_id`, `claim_id`, `passage_ids`, `text` and `inference_kind`, which is `author_claim` or `researcher_inference`. For example:

```json
{"sentence_id": "S-att", "claim_id": "dp-2024:att", "passage_ids": ["P-att"],
 "text": "Employment ATT = −2.6 percentage points.", "inference_kind": "author_claim"}
```

The report checks each sentence against the same adopted, currently inspected original and registered claim. It uses the claim-record sentence and quantity checks, retaining signed amounts, units and notation; an author quantity must also occur in the cited original. A simpler explanation can select fewer details. Retain the quantities from its cited evidence. Every requested study must appear at each level. `summary`, `terms`, `people_places` and `issue_answers`, when supplied, have the same sentence shape. Read existing `reader_id`, `genre_id`, `brief_id`, `intent_id` and `requirement_ids` from the writing record when applicable; the supplied IDs refer to those existing brief or intent records.

Give two or three exercises at each level. An exercise has `kind`, `question` and `answer` (the same array of evidence-marked sentences). Across the levels cover `comparative_statics` (what changes when a parameter or constraint changes), `identification` (which assumption supports the comparison), and `external_validity` (which population or institution is within the result's domain). Refer answers to the specific page, table or equation. The report checks complete evidence references, originals and quantities; judge reasoning, the source's actual meaning and the substance of the exercises separately before distribution.

## Search appendix and handoff

After recording research selection and reading observations, generate one local, static projection from the investigation's complete L2 search-event and L3 acquisition ledgers:

```sh
python3 skills/econ-literature/scripts/research_sources.py report \
  --record work/lit/wages/corpus/source_record.json --sha256 RECORD_SHA256 \
  --spec work/lit/wages/report-spec.json --event-dir work/lit/wages/events \
  --output work/lit/wages/report
```

`--event-dir` uses the search ledger's existing response-hash validation and reads an existing `fetch_events.jsonl`; additional acquisition ledgers use repeated `--fetch-events PATH`. For a report on supplied local sources, omit `--event-dir` when the search history is absent. Allocate a separate output directory reserved for reports, and preserve the corpus, original and ledger directories. The operation reads saved local inputs and preserves the corpus, observations and search ledgers.

- `evidence-extracts.json`, `.md` and `.csv` give issue/claim IDs, source edition, page ranges, original characters and hashes, locator and context, translations and notes. The optional `digest` spec produces `literature-digest.json`, `.md` and `.csv` with per-sentence evidence locations and exercises.
- `search-appendix.json`, `.md`, `search-queries.csv`, `search-candidates.csv`, `search-fetches.csv` and `search-counts.csv` retain all search events (zero, errors, unsearched queries and hits), all hit occurrences, the attempts and candidate disposition, unmatched and search-external acquisitions, and medium/language counts. The hit denominator is response rows; the other counts refer to distinct candidate editions within each medium and language, with separate unique study and unidentified-candidate counts. `fetched` means original bytes or a successful source acquisition, `body_status` describes corpus extraction, `read` means a current verified observation, `adopted` means read and explicitly selected, and `failed` means at least one failed source attempt. An edition can have both a failed and a successful attempt; index retrieval is separate. `edition_status` consolidates the same edition across groups. Count duplicate editions as one body of evidence.
- `ranked.md` reproduces the stored corpus ranking and full candidate disposition in the same projection; `literature-handoff.md` gives the stop reason, prioritized original readings (choose up to four by `priority_document_ids`, otherwise the first four adopted originals with extracts), issue locators, decision notes, missing originals, alternative leads and failed searches/acquisitions. Pass the latter to the existing HANDOFF literature field. Record zero results as successful empty searches, and metadata candidates as discovery records until their originals have been inspected.

For a private seminar handout or appendix, use the generated Markdown in the adopted Quarto/Pandoc document or the existing [LaTeX artifact path](../../econ-writing/references/result-artifacts.md#default-latex-family). For example, a private Quarto file can use `{{< include report/evidence-extracts.md >}}` and `{{< include report/search-appendix.md >}}`; render with the project's normal Quarto HTML/PDF stages. For TeX, feed the same Markdown to the existing Pandoc LaTeX adapter, preserving its language/direction attributes and the project fonts. The JSON/CSV retain the literal originals and identities regardless of rendering. Separate original text, translations, inferences, and selection status in every format. Before choosing excerpts for a public work, review the rights, relevance and the private annotations; the report files remain research records and publication requires a separate selection and review.
