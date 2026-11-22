# Literature procedure

Literature work serves a step of the [economist's procedure](../../../runtime/ECONOMIST.md): the closest existing answer for the question (step 2), the models and prior estimates for the mechanism (step 3), the designs and calls for the method (step 4), or a citation and an institutional fact. Work through the steps in order and fill each block in the worksheet; pair each worksheet claim with the passage that supports it.

Three rules hold throughout:

1. **Read the source passage.** A finding counts once its passage, table or equation has been read in the actual edition. A search result, abstract or unread citation is a lead.
2. **Claim type decides the evidence.** A definition needs the defining text; an event needs a dated record; a causal effect needs the identifying comparison; a frequency needs the sampling frame and denominator.
3. **Independent evidence.** Copies, syndication, shared datasets and circular citations count once.

## L1. Source question

Fill:

```
Step served:          question / mechanism / method / citation / institution / data
Claim to establish:   <one sentence>
Claim type:           definition / event / causal effect / frequency / proposition / implementation
What would settle it: the passage, table, equation, code or record
```

## L2. Search

Reuse known determining passages first. Retrieve the original source needed for the pending economic claim; expand the search when it can materially strengthen that claim. Select one source per sequential search. The commands below support targeted discovery and an explicitly requested broader literature search:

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
