# Slides, materials and rendering

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py skills/econ-writing/references/artifact-writing.md SECTION` (its number or title).

- S0. Choose the genre and its template
- S1. Talk plan
- S2. Compose slides
- S3. Type sizes and templates
- S4. Results-based materials
- S5. Other documents
  - Academic documents and research correspondence
  - Client report
  - Replication README
- S6. Render and read
  - Figures at publication size
  - Render from the adopted result or a dated release
<!-- END GENERATED CONTENTS -->

Talks, meeting materials, research sites and the rendering of every artifact. The content comes from the worksheet and saved results; text follows [WRITING](../../../runtime/WRITING.md). Work through the steps in order and record the output paths in section 7 of the worksheet.

## S0. Choose the genre and its template

For a new artifact or the revision of an existing manuscript, select the genre, research type, author stance, outlet, writing profile, reader and template separately. An empirical paper can describe an estimate in one paragraph and recommend a policy in another. Keep the policy brief genre when economists are the intended readers. Choose the form by what the reader needs to know or decide; use [REPORT](../../../runtime/REPORT.md) for the operation record and handover.

Use `resolve_template` in [genre_structures.py](../../../harness/genre_structures.py) with the request, the existing manuscript and any stated genre. A stated genre takes precedence over clues in the request and manuscript; otherwise record the inferred genre with its reason. Interpret LaTeX and Quarto markers and headings as evidence of genre in light of the intended use. When the genre lookup returns `genre=None`, retain the original structure and use ordinary revision. Choose `memo` with research type `research` for a finding-led research memo; use the policy memo structure for a policy choice. Use the selected genre and brief to review the argument in an unmarked research memo or supplied manuscript as well as in a generated skeleton. Pass the resolved selection and current storyline to `inspect_structure` when available; the returned outline and review guidance serve the reader’s review. Take journal submission requirements and saved template names from the specified instructions or template reference.

Use `resolve_stance(stance, text=paragraph, speaker_role=role)` to record the stance of each paragraph where its speech act matters: description, recommendation, rule, request, proposition or decision. Preserve the condition of an economic proposition. Classify the statement of an estimated effect as a description, and a proposed action as a recommendation. A referee recommends; the editor decides. Establish the speaker's authority from the brief. Apply the reader and credited author contract of [G1a](paragraph-workflow.md#g1a-versioned-writing-requirements-w1) for the source of author experiences and the authority to send material.

For example, to prepare an empirical paper for an explicitly selected submission template:

```python
from genre_structures import resolve_template, bind_template, skeleton, inspect_structure
from paragraph import seal_requirements

selection = resolve_template(
    "paper", "empirical", stance="description",
    outlet="Journal submission", profile="research-group", reader="economists",
    template="submission", user_root=user_templates, project_root=project_templates,
)
brief = bind_template(brief, selection)
requirements = seal_requirements(brief, sources)
draft = skeleton("paper", "empirical", "en", storyline, "quarto", selection=selection)
structure = inspect_structure(draft, draft=True, selection=selection)
```

Use the actual authorized template roots, brief, sources and storyline. Save the selection's template reference (ID, version, digest and source) and selection reason with the brief before architectural design. Retain the complete selection for the matching skeleton and structure inspection. Keep the existing W1 reader, author, requirements and outlet constraints in the brief. Follow G1a to revise it when the template or submission instructions change. Derive the estimand and findings from the adopted study design and evidence at every template version. [Profile](profile.md#select-and-extract-a-template) explains the resolution order and how to extract a template.

Use `check_applicability(genre, rule_ids, candidate_counts=..., selection=selection)` when choosing the applicable structure and expression checks. Record the rule IDs applied and exempted, their reasons and the exempted candidate counts; use the existing common dictionary for every genre. For example, slide fragments serve a result title, and meeting bullets record decisions and assigned actions. The function returns the common, genre-specific and template-added checks in `required_checks`. Keep the scope, quantities and result references protected in every genre. A 2.6 percentage-point effect on treated municipalities, with its 0.8-point standard error, keeps both numbers and its population in a paper, a slide, a memo and a letter.

## S1. Talk plan

Follow [Imitate exemplar documents](../../../runtime/WRITING.md#imitate-exemplar-documents) with talks. Collect five or more decks that economists gave for a talk of the same kind (a job-market or seminar talk on a paper of the same design, a policy briefing at a central bank or ministry) and go through each one, slide by slide: what the first slides show, when the main result appears, how a result slide pairs its figure with its title and how much text sits on it. Write each slide, and each title, line and spoken sentence on it, with the slides of the same function from at least three decks open, tracing what they put on the slide and leave off, their order, and their expressions, phrasing and vocabulary:

```sh
python3 harness/exemplar_pages.py read DECK1.pdf DECK2.pdf DECK3.pdf DECK4.pdf DECK5.pdf --record work/<topic>/imitation.tsv
python3 harness/exemplar_pages.py open "page 4" DECK1.pdf --sentences --record work/<topic>/imitation.tsv --render work/<topic>/exemplar-pages
python3 harness/exemplar_pages.py beside work/<topic>/imitation.tsv
```

Add each slide title and line to the imitation record with `harness/exemplar_pages.py trace`, naming the exemplar slides it was built from (`FILE page N ¶P.S`). `harness/genre_structures.py` generates the typesetting scaffold from one `ers-storyline-v1` JSON record. It carries the research question, answer and quantity IDs, identification or driving assumptions, ordered results with quantity and exhibit IDs, mechanism, contribution and economic consequence.

Start from [W1–W2](paper-workflow.md#w1-argument-sheet) and the adopted main-text results in A5 of the [analysis sequence](../../econ-data/references/workflow.md#six-stages-of-data-analysis). Select the minimal robustness for those claims in A6; their inference comes from the A5 package output. When new evidence changes an answer, revise the relevant claims and exhibits before composing. Plan each frame by the question it answers, the role of its answer in the argument, the saved evidence and the reason the next frame follows. Keep the comparisons and conditions that determine the answer together; give auxiliary results a place near the conclusion they qualify. Put detail needed for discussion on backup slides, and keep other runs in the work record.

```sh
python3 harness/genre_structures.py skeleton --genre seminar --research-type empirical \
  --language en --format beamer --storyline story.json --include preview > talk.tex
```

Use the same storyline and slot IDs in both languages. Read the titles in sequence beside the exemplar decks: the question introduces a comparison, the comparison establishes a finding, and the finding raises the next question. Place a results preview where the exemplar decks place it.

## S2. Compose slides

1. Assign one reader question, answer and `primary_message_id` to each body frame. Take the title form from the exemplar slides of the same function; the scaffold's default joins a role label and the message with `: ` or `：`, and the label goes when the title itself poses the next question, names the comparison shown in a figure, or states a concrete finding supported by the frame. For example, use “Does the wage gap narrow with experience?” → “Wage profiles by region” → “The gap widens with experience,” or `経験とともに地域間の賃金格差は縮まるか` → `地域別の賃金プロファイル` → `経験とともに地域間の賃金格差は広がる`. Choose the title by what it tells the reader, retaining the role label for other messages. Give a data, model or identification frame the proposition it establishes, and a result frame its finding. Use the registry’s short label when the full label exceeds the one-line width. The title page, references, appendix dividers and backup frames are exempt. Record the main placement and any re-display with the registry’s quantity roles.

   Bind each result slide to one saved result file and state its finding in the title. The deck lint checks the result and data file identities and matches the numbers in the title against that slide's saved result.
   For a generated deck, set `title_kind` to `question`, `figure_comparison` or `result` in the localized `frame_messages[genre][primary_message_id]` object alongside `en` and `ja`. A figure comparison requires a bound exhibit ID. When editing a marked source, retain that kind in the `ers-slot` marker. The selection changes the title and keeps the slot, message ID, exhibit and quantity bindings and dependencies. Read the title against the slide's evidence to confirm that the question, comparison or finding is concrete.
2. **Japanese wording** follows the Japanese passages selected under WRITING section 2. Use a single line when the reader needs one relation, and bullets for parallel facts or comparisons. Use the slide profile and S3 type sizes. Judge readability and content at presentation size beside the exemplar slides of the same function. Remove auxiliary content or divide the comparison at the same type size. Use Markdown bullets in Quarto and editable meeting bodies. Use the native `itemize` environment when editing the generated Beamer source.
3. Give the exhibit the area it needs to show the decisive comparison. Put the shortest useful interpretation next to it: the relevant series or panel, magnitude in economic units, and the condition or mechanism that determines the finding. For an exhibit used on several frames, give each re-display a different comparison and corresponding title. Record the interpretation a display supports in `metadata.public_claims` when the display carries one.
4. **Layout from the exemplar slides.** For each slide type (title, claim with figure, claim with table, equation, summary), render the slides of the same function from the S1 decks (`harness/exemplar_pages.py open "page N" DECK.pdf --render DIR`) and trace their arrangement: reading order, figure and text proximity, emphasis, whitespace and legibility. Record the deck and page per slide in the imitation record.
   **Meeting-bundle layouts**: `stack` for a claim with a wide table; `figure-left` for a figure beside its interpretation; `figures` for comparable panels on common scales. Population, period and units sit beside the exhibit. Dense content is split across slides at the same type size.
5. **Theory and econometrics talks** select the research type in the registry. Meeting bundles place saved displays by their Gallery IDs.

## S3. Type sizes and templates

| Element | Screen slides (Quarto) | Beamer | HTML document |
|---|---|---|---|
| Page | 1280 × 720, top-aligned, 7% margin | 960 × 540 pt, top-aligned, 54 pt side margins | 44 rem column |
| Title / heading | 40 / 32 pt | 40 / 32 pt | 34 px / 25 px |
| Body, bullets, tables, captions | 28 pt (37.33 px); line height 1.45 | 28 pt | 18 px, line height 1.8 |

Page numbers sit at the lower right of every slide. Templates: paper `tex/paper/ecta_template.tex` (econsocart), Beamer `tex/slides/main.tex` (metropolis, Waseda colors, Harano Aji fonts), Quarto `tex/paper/quarto_template.qmd` and `tex/slides/quarto_template.qmd`, meeting `tex/slides/meeting_template.qmd`. Fill used slots from the worksheet under WRITING and remove unused sections and frames. Complete every retained slot before rendering. `scripts/build_latex.py` (under the ERS root) handles LuaLaTeX, citations and keeps the previous PDF when a build fails. Revise the `.tex` source with the source checks (`harness/genre_structures.py lint`; `skills/econ-writing/scripts/manuscript_check.py` checks the Markdown draft before conversion) and build the PDF once with `scripts/build_latex.py` when the reader needs it; a hand-written build script or repeated compiles to inspect pages repeat the same check at higher cost.

## S4. Results-based materials

Compose text and slide bodies with named statistic tokens and project their numerical draft through the scalar input contract, caller command and completion criterion in [Artifact scope](result-artifacts.md#artifact-scope) before finish. Register saved displays and generate tables and figures through the existing [result artifacts](result-artifacts.md) producers and research DAG. Meeting materials come from saved displays and progress records ([meetings](../../../harness/meetings.md)), with editable Markdown, Quarto rendering and native Google Slides editions.

For a research meeting, write the summary and story, build the skeleton from the claim titles, then place exhibits. Open with the prior agreement, new fact, meeting question and current answer. Select the most consequential change, its supporting comparison and how it changes the research decision. Give each hypothesis a decision criterion and verification status. Close as the exemplar meeting documents close. Choose the panel by what the audience needs to follow the claim.

| Panel | Condition |
|---|---|
| Single (`single`) | One exhibit shows the comparison and supports the title. |
| Exhibit + premise (`exhibit_premise`) | The conclusion changes with the premise. Show the premise in the main slide area. |
| Exhibit + method (`exhibit_method`) | The reader needs the calculation or comparison method to read the exhibit. |
| Exhibit + interpretation (`exhibit_interpretation`) | The exhibit needs a step from observation to interpretation and research implication. |
| Two-exhibit contrast (`exhibit_contrast`) | The difference between two exhibits establishes the claim. |
| Overview + detail (`overview_detail`) | The full distribution locates the feature and the detail shows its magnitude or shape. |
| Prior + new exhibit (`prior_new`) | A new estimate or source changes the interpretation of a result already discussed. |

## S5. Other documents

Decision proposals and pre-analysis plans follow [proposals](proposals.md). Research sites, progress reviews and meeting records are written beside published documents of the same purpose and their content from the worksheet and project records: decisions, basis, responsibility, timing and dependencies.

For a research memo or update, open with the research answer or decision and the evidence that determines it. Use the [memo procedure](result-artifacts.md#research-memos-and-paper-exhibits) and [W1–W2](paper-workflow.md#w1-argument-sheet); organize the body by comparison and economic interpretation. In an institution note, first show the rule and comparison that determine the economic classification, then give the primary sources that establish it. Keep complete source and run inventories in the work record. The [REPORT](../../../runtime/REPORT.md) format serves operation records, test results and handovers, and cites the scientific document. When the user requests completion status, those records supply the answer.

In memos, public columns and meeting documents, use a lead proposition for each issue. Write the dependencies of a causal, theoretical or institutional argument in prose; use the [bullet rule](../../../runtime/WRITING.md#3-expression-rules) for parallel findings, steps or conditions.

### Academic documents and research correspondence

Take the outline from the exemplar documents of the same purpose and retain authorized custom headings and a requested summary page. A heading is a label for a function; a renamed identification section must still carry the identification argument. Fill each section with admitted evidence. Use the following functions to select and inspect a genre:

| Artifact | Structure and point of inspection |
| --- | --- |
| Paper, abstract or talk | Research question, identifying comparisons or assumptions, results and economic implications. For a talk, give each slide one primary message and preserve quantity and exhibit placement. |
| Meeting material | Previous agreement, new result, question under discussion, decision, owner and due date. Preserve the basis of each decision. |
| Decision proposal or policy memo | Recommended action, alternatives and their evidence, scope of effect, costs or incidence, implementation and decision conditions. |
| Client report | Commissioned question, decision and deadline; recommendation and economic magnitude; alternatives by actor and period; evidence; implementation owners, sequence, costs and monitoring metrics. |
| Institution note | Rule, applicability and effective date, affected units and exceptions, and official source. Record both the announcement date and the effective date. |
| Incident report | Observed error, affected estimates or outputs, reproduction circumstances, cause established by evidence, recovery result and owner. |
| Research update, coauthor request, referee correspondence | Adopted result or comment, original evidence or location, requested action, responsibility, deadline and role authority; see [proposals](proposals.md#c-research-updates-and-correspondence). |
| Public column | Concrete case, economic mechanism, comparison and evidence, implication. Classify each case as an observed event or hypothetical example. |
| Replication README | Purpose, data acquisition and access, environment, actual reproduction commands, outputs and comparisons, citation and rights. Use the reproduction manifest as the source of the command sequence. |

For `public_column`, first state whether the case is an observed event or a hypothetical example. An illustrative household budget demonstrates a mechanism; a population effect estimate requires evidence on the named population. Carry the evidence's actual population and time period into the interpretation. An anecdote attributed to the author uses an admitted source ID from `experience_source_ids`, with the authorized voice of the brief. Derive the reader's decision or action from the evidence. Select author experiences from the admitted sources and use source details authorized for the intended circulation.

### Client report

Select `consulting_report` for a completed economic consulting report for a client decision maker, with the research type determined by the analysis. Collect and read through published reports of the same kind (economic consulting reports, central bank and ministry analyses, research institute reports on a comparable decision) and write each part beside them under [Imitate exemplar documents](../../../runtime/WRITING.md#imitate-exemplar-documents). Generate the Markdown scaffold with `harness/genre_structures.py skeleton --genre consulting_report --research-type general --language ja --storyline FILE --format markdown`. Select the other applicable research type when the analysis supplies its method. The scaffold carries these slots; their order and form follow the exemplar reports:

| Slot | Content |
| --- | --- |
| `decision_requested` | Commissioned question, the decision the client must make, and its deadline. |
| `recommendation` | Answer to the decision and its economic magnitude. |
| `comparison` | Alternatives on a common basis, by affected actor and period, with economic quantities and units. |
| `evidence` | Adopted evidence supporting the comparisons, with source and result references. |
| `implementation` | Responsible actors, sequence, costs and monitoring metrics. |

Add `summary` (executive summary) at the front, `sensitivity` after the evidence, and `method` and `appendix` (technical appendix) at the end when the reader needs them. The sensitivity section gives assumption ranges that move the conclusion's quantity. The technical appendix links calculations, definitions and additional exhibits to the evidence used in the body. Use `--include` for each optional slot and preserve the generated bindings. `harness/genre_structures.py lint FILE` checks the bindings and numbers of the marked source; read the report beside the exemplar reports before delivery. Render the inspected source to Word when the client requests DOCX.

Write the report in the words one colleague uses with another (Zinsser 2001, ch. 16). Each sentence names the unit or person that acts and the action it takes, in place of a concept noun (`profitability`, `utilization`, `implementation`) or a category term (`facility`, `end user`); a euphemism gives way to the number and the people it covers, as `downsizing` gives way to the number of staff laid off. State the request and the recommendation directly, in the voice (`we`, `you`, 当社, 貴社) the exemplar reports use. A technical step is written as the action a reader can picture, beside a comparison from the reader's own work.

### Replication README

Use `replication_readme` to plan and inspect the documentation function; the deliverable producer is `harness/reproduction.py` and its `write_readme(package, config, stages, records, metadata)` function. Populate the existing `documentation` fields in the reproduction configuration: the overview, data availability and rights, code license, data source/version/access/license/citation, observation unit, period, variables and sample, hardware and runtime, randomness, exhibits and references. Supply the actual selected stages, execution records and package metadata.

| Documentation function | Existing evidence |
| --- | --- |
| Purpose and identity | Overview, Git revision, inventory, `project/manifest.json` and `metadata.json` |
| Data and access | Documentation declarations and the metadata source map for approved copies; procedure for data withheld from the package |
| Environment and commands | Recorded interpreters, packages, stage execution argv and the producer's verify/environment/reproduce instructions |
| Expected comparisons | The metadata's expected outputs and recorded comparisons by stage, with result and exhibit references |
| Citation and rights | Documentation declarations, data and code licenses, references and the package input inventory |

Run `inspect_replication_readme(body, config=config, stages=stages, records=records, metadata=metadata)` on the producer's README. Check that the commands, environments and expected outputs correspond to the actual selected reproduction package; use recorded execution commands and saved comparisons for every documented result. Pack authorized inputs, provide an access procedure for other data and keep secrets and private research records outside the shared package. A marked skeleton serves as the plan; deliver the producer's Markdown and PDF editions.

## S6. Render and read

Build through the existing path (`make build-slides`, `make slides-pdf QMD=...`, `make build-paper`, `harness/research.py meeting render`). Inspect new and changed slides at their actual projection size, and other new or changed exhibits at their published size. Also inspect affected rendered pages on explicit user instruction or when an evident rendering error is observed:

```
Page <n>:   title and central claim match the adopted plan; decisive evidence and interpretation are adjacent;
            comparison, numbers and conditions match the saved result; labels and intervals legible;
            evidence prominence, reading order and rendered body size (pdffonts or measurement) as in S3
```

Repair at the producer (text, layout or result), rebuild, and inspect the affected pages again. Compare total duration with speaking time when the user requests that check.

### Figures at publication size

Choose a format from the comparison in the saved result and its `kind` and `coordinate_type`. Take the title, axes and notes from the corresponding exhibits of the exemplar papers (`harness/exemplar_pages.py open "figure N" PDF... --render DIR`); the [worked exhibits](models/figure-tables/figure-table-examples.md) show the plotting code.

| Saved comparison | Worked exhibit |
|---|---|
| Change over time or shares by group | `fig-trend`, `fig-choices` or `fig-composition` |
| Distribution or association | `fig-wages`, `fig-hours` or `fig-hours-dense` |
| Estimated effects with intervals or geographic levels | `fig-coefficients`, `fig-event` or `fig-regions` |
| Summary statistics or estimates in a table | Descriptive table or `tab-regression` |

Choose the result that answers the slide’s question and state the answer in its title. What the exhibit and its notes carry follows the exemplar slides. Devote space to the primary contrast and place the alternative scale or specification beside it when that comparison changes the conclusion. An empirical paper can retain a detailed multipanel exhibit while a talk shows the decisive panels and explains the remaining comparisons in nearby frames.

Use the [saved-coordinate renderer](result-artifacts.md#publish-figures-from-saved-coordinates) for both media. Place the 6.3×3.9 inch paper PDF at its published width and inspect its labels at 11 pt. For a 16:9 projection, place the 12.8×7.2 inch SVG on a single slide and inspect it in projection view at the 28 pt baseline. Check Japanese glyphs, minus signs, ticks, legends, line types and point shapes. Check the PDF page dimensions, SVG viewBox and PNG pixel dimensions against the preset. In the [employment example](models/figure-tables/figure-table-examples.md), trace the line endpoints and missing years, the plot's N and the saved interval endpoints to the result rows, then check the attached figure and table references in the QMD.

Inspect the final pages for fit, clipping, numbering and the placement of each exhibit. Read the title, main display and explanation as a reader would: recover the comparison and its implication, then compare that reading with the adopted claim and source. Use W5 to correct a mismatch in content or prominence. Save the result ID, exhibit ID, preset, document path and rerun command with the delivery record. Sources are H §22.9 and §28.6.

### Render from the adopted result or a dated release

Use the [employment project](models/research-publication/workflow.md) for a Quarto article with inline result keys, figure and table links and a BibTeX citation. Open the current article from `paper-drawing.outputs.html`. For a talk, take the result ID and theme SHA-256 from the dated release. The worked Marp deck sets a theme and uses an exact CLI version. The Touying deck uses section and slide headings, 16:9 pages, 28 pt body text, a main figure and an appendix. The TeX models load a relative PDF figure and the article uses the same BibTeX key. Sources H §§25.1–25.5, 26.3–26.5 and 28.1–28.6, and E `docs/workflow/reporting_pipeline.md:93–147,173–209`, `slide/README.md:1–7`, `slide/weekly_iterations.md:1–13`, `package.json:24–27` at `6b3ea9b`.
