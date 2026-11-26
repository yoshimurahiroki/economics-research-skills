# Profile economics prose

## Profile

1. Derive shared form conventions from several originals in the user's library and save them in `profiles/`: notation, quantities, exhibits, citations and layout.
2. Keep expression and completion rules in [WRITING](../../../runtime/WRITING.md); source texts and excerpts stay in the private library.

## Select and extract a template

The profile supplies notation and expression conventions; the template supplies section functions, headings, length guidance and checks. Choose the profile, outlet, reader, stance and genre independently in [Artifact writing S0](artifact-writing.md#s0-choose-the-genre-and-its-template). A journal's heading conventions or page limit do not authorize a change in the identifying assumptions or the reported standard errors.

### Selection and version

1. Use `list_templates` in [genre_structures.py](../../../harness/genre_structures.py) to inspect the eligible templates. Give `resolve_template` the explicitly selected template ID, research genre and type, and the authorized user and project template roots. Among templates with the same ID, use the designated user's template first, then the project's, then the registry's built-in structure. When no named template was requested, use the existing genre structure. Do not guess a close template name or silently adopt a different publication's rules.
2. Store a template as JSON inside the authorized root. Absolute paths, paths escaping that root and links to unauthorized locations do not identify eligible templates. Validate the structure before adopting it. Use custom headings, slot order, optional sections and additional checks; retain the required economic argument, slot dependencies and quantity, claim and source references of the existing genre.
3. Record `template_ref` (ID, version, digest and source), the reason for selecting it and the independent genre/stance/outlet/profile/reader choices through `bind_template(brief, selection)`. Save them with the W1 writing brief before generating the blueprint. Keep the resolved selection with that version of the requirements and pass it to skeleton generation and inspection. Following [G1a](paragraph-workflow.md#g1a-versioned-writing-requirements-w1), adopt a new requirement version when the selection changes instead of rewriting the old record.

### Extraction from supplied exemplars

Use originals supplied by the user and authorized for template extraction. Compare several exemplars of the same purpose. Record their source IDs, the recurring headings, each heading's economic function, typical length, optional sections and applicable checks. For example, a section headed “Evidence from the eligibility threshold” serves the identification function; “Effect on take-up” can serve the results function. The researcher confirms the function mapping and any rules before adopting them. An absent section in an exemplar is not authorization to drop a required argument.

```python
from genre_structures import extract_template

template = extract_template(
    documents=[
        {"text": paper_1, "source_ref": "approved-paper-1"},
        {"text": paper_2, "source_ref": "approved-paper-2"},
    ],
    template_id="submission", version="1", genre="paper",
    research_type="empirical",
    headings={
        "Abstract": "abstract",
        "Introduction": "introduction",
        "Data": "data",
        "Evidence from the eligibility threshold": "identification",
        "Effect on take-up": "results",
        "Conclusion": "conclusion",
    },
    authorized=True,
)
```

Use the actual supplied Markdown, Quarto or TeX sources and their authorized structural headings. Review the extracted template with the user: headings, slot order, length guidance, optional sections, check IDs and source references. If an original provides a style convention (for example a numbered section layout), record the convention, not the original text. The template is a record of structure, not an excerpt collection: omit the article's body, unpublished estimates, author details, private data and identifying anecdotes. Use functional headings in place of unpublished findings or sensitive labels. Do not save passages from the supplied originals as template defaults.

Save only the adopted structural record in the authorized user or project root, with the selected ID and version. List or resolve it again to obtain its digest. The resulting skeleton is filled from the new work's admitted evidence and the intended reader, not from content in the exemplar.
