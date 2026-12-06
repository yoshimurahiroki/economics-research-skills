# Edit research meeting materials from saved results

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py harness/meetings.md SECTION` (its number or title).

- Create a bundle
- Edit prose and structure
- Edit in the GitHub browser
- Create an independent Google Slides edition
- Dependencies and saved content
- Official specifications and templates
<!-- END GENERATED CONTENTS -->

Select research artifacts in the local marimo interface and build materials from the previous decisions, tasks and GitHub progress. A material bundle consists of `meeting.json`, `content.md` and the selected `assets/`. Supported outputs are HTML slides, Markdown, PDF through the existing Beamer templates, and native Google Slides.

1. **Selected result → bundle.** Register the [public claims and numerical uncertainty](../skills/econ-writing/references/result-artifacts.md#save-displays-at-analysis-or-registration) at Gallery, then select its resolved `public_text` and saved rows. Keep conditions, diagnostics and producer identities in the bundle's metadata and internal record. Public claims state quantities and actual outcomes under [WRITING](../runtime/WRITING.md); conditions, failures and sample accounting stay in that metadata.
2. **Adopted argument → document.** Supply section prose through `section_content` or `content.md` using the saved result and the borrowing procedure in WRITING. Retain restrictions internally with their scientific owner; the section states quantities, mechanisms and outcomes under WRITING.
3. **Rendered material → user.** Inspect the generated body, labels, captions and speaker text through WRITING's finish step. Repair the producing field, regenerate and inspect the selected formats.

Saved-result mechanical fields: estimate `2 pp`; SE `0.5 pp`.

## Create a bundle

Use the registered case ID to save its summary. For a GitHub case, supply a saved connector snapshot when one is available. For a local case, omit the `--github` option.

```sh
python harness/state.py --root "$PROJECT" project-view CASE --role manage --view summary \
  --save meeting-summary.json
python harness/research.py gallery select --root "$PROJECT" \
  --registry analysis/gallery.json sample-table main-event-study \
  --output selected-results.json
python harness/research.py meeting create --root "$PROJECT" \
  --selection "$PROJECT/selected-results.json" --project-view "$PROJECT/meeting-summary.json" \
  --output "meetings/$DATE" --kind meeting --date "$DATE"
python harness/research.py meeting confirm --root "$PROJECT" --bundle "meetings/$DATE"
```

Set `PROJECT` to the absolute project path and `DATE` to the date in the request or meeting schedule. Supply `--issue-url` for the meeting's registered Issue when it has one. For a revised draft on the same date, choose a fresh directory such as `meetings/$DATE-r2`. Confirm after the research lead adopts the decisions and next actions.

Confirmation assigns the bilingual meeting number in `project/PROJECT_ID/ledger.json`. The project view supplies the project ID. Supply `--project-id` for a standalone project. After the first confirmation, an omitted `--previous` selects the latest confirmed meeting. An explicit `--previous` selects that same predecessor. Task IDs or issue URLs key the carried to-dos. The current task snapshot records closures and cancellations once.

Before creating the bundle, add the agenda, hypotheses, discussion and meeting closure to the saved project view. Example fields for the employment study:

```json
{
  "project_id": "employment",
  "adopted_decisions": [{"id": "employment-figure-sample", "text": "Use the eight-store sample for Figure 1 and Table 1."}],
  "revised_claims": ["Report the difference in state means for the common sample."],
  "open_issues": ["Check the sign of the gap as each store is dropped in turn."],
  "continued": ["Draw Figure 1 from the saved state means."],
  "stopped": [],
  "target_state": "The figure and table use the same state means and the store-level sensitivity table is ready.",
  "next_actions": [{"id": "palette-42", "title": "Release Figure 1", "owner": "Mei", "due": "2026-12-04", "deliverable": "Figure 1 HTML and PDF"}]
}
```

Use lists for revised claims, open issues and changes in work. Use an empty list for a field with zero items. Describe the outcome expected at the next meeting in `target_state`. Confirmation saves all five fields in the ledger and carries each active action's owner, date and deliverable. Set `agenda` and `hypotheses` to labelled Markdown in the order the exemplar meeting documents use; the [scaffolds](../skills/econ-writing/references/models/README.md) carry the field labels. Use `discussion` for the evidence considered and the choice it informs.

Choose `--kind` from the templates below and use a new destination directory. The CLI and marimo use the shared genre registry and presentation templates.

| `--kind` | Content | HTML / PDF |
| --- | --- | --- |
| `brief` | Research question, data and sample, analysis specification, saved results, interpretation, next work | Document / Econometrica |
| `progress` | Previous decisions, completed outputs, current work, results, next work | Slides / Beamer |
| `proposal` | Research question and estimand, adopted plan, descriptive statistics, design consultation, decision | Slides / Beamer |
| `results` | Research question, design, sample, Table 1, main results, event study, additional results, interpretation, current decision, next work | Slides / Beamer |
| `meeting` | Previous decisions and tasks, current work, results, interpretation and decisions, next tasks | Slides / Beamer |
| `model` | Actors, choices, objectives and constraints, information and timing, notation, optimization, equilibrium, propositions and derivations, comparative statics, numerical solution, counterfactuals and welfare | Slides / Beamer |
| `structural` | Model, observed variation and identification, data, likelihood or moments, solution method, structural parameters, fit, counterfactuals, welfare, sensitivity | Slides / Beamer |
| `appendix` | Notation, model, derivations and proofs, identification, data construction, estimation and inference, numerical computation, additional results | Document / Econometrica |
| `manuscript` | Data, empirical specification, results, exhibits, interpretation | Document / Econometrica |

Keep templates in the existing `tex/slides/meeting_templates.json`. Initialize manuscript Data, Specification and Results sections from `data_description`, `specification_description` and `results_summary` in `project-view`, applying [WRITING](../runtime/WRITING.md) to these inputs and any automatic summaries. Edit the prose in `content.md` by that procedure. Exhibits retain the selected result IDs and saved values.

Put the `ers-storyline-v1` object at `project-view.storyline` and set `project-view.research_type` to `empirical`, `theory` or `econometrics`. The management layer loads the agenda, status, hypotheses, discussion, adopted decisions and task records. The research layer uses the storyline and Gallery selection. Empirical meeting slots display a descriptive table with N and units, a raw time series or binned scatter for comparisons, a regression table, an event study and additional exhibits. When a role has several result frames, assign exhibits to the relevant result’s `exhibit_ids`.

For each content slide, set `meeting_evidence.premise_required` in its storyline slot or result. Give any premise that changes the conclusion its own `Premise` line or the Japanese equivalent shown in the meeting template in the slide body. For a slide with an exhibit, set `meeting_evidence.reading` to `direct` or `interpretation` and choose the panel listed in [writing guidance](../skills/econ-writing/references/artifact-writing.md#s4-results-based-materials). An interpretive slide gives observation, interpretation and research implication in that order. For a saved bundle, set these fields on its `sections` row through the section editor. Lint standalone decks with `python harness/genre_structures.py lint DECK`.

Use `--kind data_verification_sheet` for the seven registry sections and `--kind research_handback` for the comparison, sample, specification decisions and hand-back files. Select saved Gallery results through each section's `exhibit_ids` or the saved item's `metadata.report_slot`. Reuse the claim and quantity IDs from the verification sheets in the hand-back summary. Set `decision_id` on a result to link it to the adopted specification decision. Use `source_references` on either genre's claims to pin a source file and any JSON keys or original document locators.

The rendered edition records its placement catalog in `render.json`. For a standalone marked manuscript, set the saved Gallery registry with `genre_structures.py skeleton --gallery` and keep the scalar trace beside the manuscript as `MANUSCRIPT.scalar-trace.json`. The finish receipt stores the catalog and reports missing placements once.

Issue a draft after rendering its outputs. The ledger assigns a draft number and records its parent, hashes, placement catalog and claim, quantity and exhibit diff. A retry with identical inputs yields the issued record.

```sh
python harness/research.py meeting issue-draft --root "$PROJECT" --project-id CASE \
  --draft-id entry-revision --parent-draft entry-first \
  --manuscript paper/manuscript.qmd --output paper/manuscript.pdf
```

Set `project-view.language` to the document's language tag, such as `ja` or `en`. The bundle retains it as `meeting.json.language`; rendering uses that value for generated table names and other localized labels. Existing bundles use `ja`.

Set `project-view.abstract` to the completed article abstract. The bundle preserves it in `meeting.json.abstract`, and the article renderer places it before the chapters. Add complete chapters through the existing section operations and order them with the saved exhibits. The subscription producer consumes its registered bilingual profile as a complete manuscript.

For theory and structural materials, supply section IDs and adopted Markdown prose in the same `project-view` object's `section_content`. Send equations and explanations to sections in the selected template, such as `model`, `information`, `optimality`, `equilibrium`, `propositions`, `identification` and `numerical`. Borrow and imitate corresponding source text, adjusting the prose to the adopted model contract's actors, constraints, information and equilibrium conditions. State the identified parameters and observed variation, optimality conditions and numerical methods, and the primitives held fixed in each counterfactual. Put notation and definitions in `notation`; put propositions and proofs in `propositions` or the appendix's `derivation`. Supplied prose takes precedence over automatic summaries. Section IDs must belong to the selected template.

```json
{
  "research_question": "<research_question>",
  "section_content": {
    "model": "<model>",
    "identification": "<identification>",
    "numerical": "<numerical>"
  }
}
```

These mechanical placeholders identify input fields for `--kind structural`; apply the source-first procedure above to their content. Actual materials specify the adopted demand equation, instruments, cost structure, equilibrium selection and executed results. `section_content` supplies document content; analysis specifications and saved results remain at their scientific owners.

The template's `artifact_role` determines where descriptive statistics, main results, event studies and additional results appear. Set the selected result's `metadata.report_role` to `descriptive`, `main`, `event_study` or `additional` when its role is explicit. Otherwise placement follows the saved exhibit type. Keep the main-result summary before its exhibits. The bundle retains findings, interpretations, issues and adopted judgments internally; the author selects the supported public argument into `section_content`.

Structural materials also place saved `report_role` values `parameters`, `model_fit`, `counterfactual` and `welfare`; theory materials place `notation`, `mechanism` and `comparative_statics`. Use an exhibit's dedicated section when available. Use the selected template's existing exhibit section for other exhibits. Display structural parameters with their estimated, calibrated or fixed status and units; fit with observed and model moments; and counterfactuals with scenario-specific prices, quantities, profits and welfare. Use separate gallery panels for quantities with different units. Carry each exhibit's `model_contract`, `scenario`, `parameter_definition`, parameter treatment, state-value definition, terminal condition, and stock/flow timing into the materials.

Standard regression tables inherit the `presentation` assembled by Gallery from saved values. Markdown and native Google Slides tables use the same column groups, coefficient rows, labeled numerical standard-error rows and model information. Their public text comes from the selected result's resolved projection. Retain original numeric rows, internal notes and result IDs in the bundle.

`project-view` retrieves GitHub Issues / Projects registered through the existing `project-bind`. `--github` accepts a connector-acquired snapshot. The bundle's `task_snapshot` records the meeting's state; edit current ownership, deadlines, priorities and progress in GitHub. Keep research specifications and scientific results in the existing ERS canonical sources.

Map the optional [publication stage](state.md#github-issues-and-projects) at `github.fields.publication_stage`. Task lines carry its current value beside the Issue link, assignees and due date; the bundle retains the same value in `task_snapshot` and `next_actions`. Refresh the saved project view and create the next meeting edition after a stage change. Existing saved scientific exhibits supply the new edition's results.

Carry forward authored decisions and tasks from the previous bundle's `content.md`; `next_actions` supplies saved task inputs. Select tasks completed since the previous meeting. Each exhibit retains its result ID, sample, observation unit, comparison, period, units, estimate, standard-error and interval definitions, and producing source. Route findings and adopted judgments through the public argument step before writing their sections. Edit prose separately from numeric values.

## Edit prose and structure

Text after `<!-- section:ID -->` in `content.md` supplies the section body. `sections` in `meeting.json` controls order, headings, visibility, layout, exhibit IDs, captions and slide presenter text.

| Target | Field to edit |
| --- | --- |
| Prose | Corresponding section in `content.md` |
| Slide order | Order of the `sections` array |
| Heading and visibility | `title`, `visible` |
| Exhibit selection and order | ID array in `artifacts` |
| Layout | `layout`: `stack`, `figure-left`, `figure-right`, `figures` |
| Caption and presenter text | `caption`, `speaker_notes` |
| Add or remove a section | Add the same ID to both files, or remove it from the structure |

The local marimo interface edits these fields through forms. Its explicit save button checks the existing saved revision's hash before writing. Change scientific definitions through the existing specification-update and result-registration paths. Presentation edits reuse saved estimation results.

Producers place each exhibit on the page of the claim it supports with `fold_into_exhibit(bundle, source_id, exhibit_id, layout=...)`, which moves the prose section's heading and body onto the exhibit section and hides the original prose page. Start the slide heading with the section's function, then state the specific result shown by the exhibit.

Editing one section preserves the other section bodies and draft text retained after a section is removed. Re-adding a removed section ID uses replacement prose when supplied and otherwise restores the retained draft. Reserve structural `<!-- section:ID -->` markers for section boundaries.

```sh
python harness/research.py meeting render --root "$PROJECT" \
  --bundle meetings/current --output outputs/current-html --format html
```

`--format markdown` produces Markdown; `--format pdf` produces LuaLaTeX output. Documents use the existing `tex/paper/pandoc_template.latex` and Econometrica class and settings. Slides use the existing `tex/slides/pandoc_template.latex`, metropolis, Waseda colors and Japanese fonts. HTML and PDF destinations contain the completed files and `render.json`. Markdown output carries its referenced images. Keep editable prose, structure and exhibits in the source bundle; regenerate intermediate Quarto, TeX and style files during rendering. `render.json` records each consumed LaTeX file's hash in `latex_files`. Prefer saved PDF, PNG and JPEG assets for PDF output; use `rsvg-convert` for SVG figures that need conversion.

Gallery's `public_text` supplies supported claims and numerical uncertainty to HTML, Markdown, PDF and native Slides. Existing diagnostic/annotation fields, complete inference definitions and producer hashes remain in bundle metadata. Public claims state actual outcomes and select population, period, units and comparison into the claim when they define its quantity; conditions, failures and sample accounting stay in bundle metadata. Preserve adopted exhibit cells and user-authored content while applying the source-first procedure to its expression and presentation; apply WRITING while composing. Place a section's `caption` after its last exhibit; speaker text uses the explicit `speaker_notes` field. English slides use 28 pt body, bullet and table text with 32 pt headings; Japanese slides use 32 pt body text with 36 pt headings, because a Japanese character carries more content than a Latin one. CSS renders 28 pt as 37.33 px; Beamer uses a 960 × 540-point page with explicit body fonts; `japanese: true` selects the Japanese sizes, and Japanese glyphs run at `luatexja-preset` scale 1. Split dense arguments across pages and render figure labels at the selected profile size. Keep a short document table's heading, rows and caption on one page. Break long table identifiers at underscores. The Pandoc adapter carries Quarto's `include-in-header` and Japanese document PDF settings through the same path.

Quarto renders prose and saved exhibits in an isolated working directory with `engine: markdown` and `--no-execute`. Select exhibits through `sections[].artifacts`; use the body for prose, equations, lists and links. Check saved exhibit hashes and write the completed version to a new output directory. `render.json` retains the input revision, consumed exhibit and template hashes, executed command, Quarto version and output hashes.

## Edit in the GitHub browser

1. Save the materials selected for publication in the repository's `meetings/NAME/` directory and set their `meeting.json` field `cloud_export` to `true`. Its initial value is `false`. Set `cloud_formats` to the selected formats, such as `["html", "pdf"]`; new materials select HTML and PDF. Keep raw data and microdata outside the material bundle.
2. Use the pencil button on `content.md` in GitHub to edit prose. Edit `meeting.json` for order, visibility and layout. GitHub's web editor (`.` key) can save several files in one commit.
3. Open the `Render selected meeting materials` Actions run. Saving the manuscript in the browser renders each format in `cloud_formats`. `Run workflow` with `format: configured` uses that selection; `html`, `pdf` and `markdown` select the named format. Summary shows the completed prose, tables and figures; the `meeting-...` artifact contains the completed materials. HTML produces a self-contained `index.html`. Existing materials default to HTML when `cloud_formats` is absent.
4. Save subsequent edits through the same browser operation. Changes rerun the affected material jobs. Renderer or shared-template changes refresh the affected materials' presentation.

The Actions selection job loads the material settings and selects bundles with `cloud_export: true`. Rendering jobs retrieve their selected directories and presentation templates. For PDF, Quarto Actions prepares TinyTeX and installs metropolis, Japanese fonts and exhibit packages. Link the material directory, Actions run and Google Slides edition in the Issue's Related research field.

## Create an independent Google Slides edition

```sh
python harness/research.py meeting google-slides \
  --bundle meetings/current --output outputs/current-google-slides.json
```

The packet contains Google Slides API `createSlide` requests and native text, table and image requests. Create a new presentation (`application/vnd.google-apps.presentation`) through connected Google Drive / Slides and supply `requests` to `batchUpdate`. Supply local PNG/JPEG files from `images` through the connected tool's image-upload arguments. For published images, `--asset-base-url` can specify the bundle's HTTPS URL.

After creation, retrieve `slides[].slideProperties.notesPage.notesProperties.speakerNotesObjectId` and use `insertText` to place the packet's `speaker_notes` in the corresponding notes shapes. Use the user's Drive `ChatGPT` folder as the destination. Edit prose, order and exhibit layout in the Google Slides GUI using the same source-first procedure and record and compare every element.

```sh
python harness/research.py meeting link-edition --bundle meetings/current \
  --url https://docs.google.com/presentation/d/PRESENTATION_ID/edit \
  --expected-revision CURRENT_SOURCE_SHA256 --kind google-slides
```

Append the returned editing URL and source revision to `editions`. Regeneration creates a new presentation and preserves the edited presentation at its existing ID. Retain the GitHub manuscript and Google Slides edition as independently editable versions.

After producing the packet, execute presentation creation, `batchUpdate`, speaker-note insertion and returned editing-URL registration through connected tools. The packet supplies their input; `editions` identifies actually created materials. `--source-revision` can specify the source version recorded in the packet. Supply the current bundle revision at registration as `--expected-revision`.

## Dependencies and saved content

The existing research DAG owns analysis and data updates. The gallery owns exhibit presentation updates. This renderer owns meeting prose and structure updates. Save the producing sources for raw data, estimates and presentation summaries during analysis. Ordinary viewing and material editing loads the selected saved results. Build a reproduction package through the existing `research.py` path when creation, update or reproduction of the corresponding artifact is selected.

## Official specifications and templates

- [Quarto execution options](https://quarto.org/docs/computations/execution-options.html): document rendering with `engine: markdown`.
- [Quarto Beamer](https://quarto.org/docs/presentations/beamer.html): heading-based slide breaks, exhibit columns and PDF presentation settings.
- [Quarto journal templates](https://quarto.org/docs/journals/templates.html): existing Pandoc templates and LaTeX output.
- [Econometrica's official LaTeX distribution guide](https://www.e-publications.org/ecta/support/) and [source repository](https://github.com/vtex-soft/texsupport.econometricsociety-ecta): sources for this project's class, settings and manuscript templates.
- [Quarto Actions](https://github.com/quarto-dev/quarto-actions): Quarto and TinyTeX configuration on GitHub.
- [Quarto figure sizing](https://quarto.org/docs/authoring/figures.html#figure-sizing): figure height in PDF slides.
- [EconAgentSkills standard tables](https://github.com/JonasWeinert/EconAgentSkills/blob/c1b8b1ef7ab59e6858fe3599a39d4732e5a76142/_skills/writing/latex-tables/examples/table_main_template.tex): coefficient and parenthesized standard-error rows and specification rows.
- [econ-research-os notation table](https://github.com/RyanPiao/econ-research-os/blob/0b206cd043f77d787932dcb149106bb648106033/skills/econ-write/templates/notation-table.md) and [Quarto chapter structure](https://github.com/RyanPiao/econ-research-os/blob/0b206cd043f77d787932dcb149106bb648106033/skills/econ-write/templates/chapter-template.qmd): connections between notation, equations, implementation and examples. ERS connects them through its existing material structure.
