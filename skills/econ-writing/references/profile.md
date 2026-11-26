# Profile economics prose

## Profile

1. Derive shared form conventions from several originals in the user's library and save them in `profiles/`: notation, quantities, exhibits, citations and layout.
2. Keep expression and completion rules in [WRITING](../../../runtime/WRITING.md); source texts and excerpts stay in the private library.

## Select and extract a template

The profile supplies notation and expression conventions; the template supplies section functions, headings, length guidance and checks. Choose the profile, outlet, reader, stance and genre independently in [Artifact writing S0](artifact-writing.md#s0-choose-the-genre-and-its-template). Derive identification conditions and reported standard errors from the adopted research design and estimates, with the journal's heading conventions and page limit governing document form.

### Selection and version

1. Use `list_templates` in [genre_structures.py](../../../harness/genre_structures.py) to inspect the eligible templates. Give `resolve_template` the explicitly selected template ID, research genre and type, and the authorized user and project template roots. Among templates with the same ID, use the designated user's template first, then the project's, then the registry's built-in structure. Use the existing genre structure by default. Match the requested template ID exactly and apply the rules of the designated publication.
2. Store a template as JSON inside the authorized root. Reject absolute paths, paths escaping that root and links to unauthorized locations. Validate the structure before adopting it. Use custom headings, slot order, optional sections and additional checks; retain the required economic argument, slot dependencies and quantity, claim and source references of the existing genre.
3. Record `template_ref` (ID, version, digest and source), the reason for selecting it and the independent genre/stance/outlet/profile/reader choices through `bind_template(brief, selection)`. Save them with the W1 writing brief before generating the blueprint. Keep the resolved selection with that version of the requirements and pass it to skeleton generation and inspection. Following [G1a](paragraph-workflow.md#g1a-versioned-writing-requirements-w1), adopt a new requirement version when the selection changes and preserve the old record.

### Extraction from supplied exemplars

Use originals supplied by the user and authorized for template extraction. Compare several exemplars of the same purpose. Record their source IDs, the recurring headings, each heading's economic function, typical length, optional sections and applicable checks. For example, a section headed “Evidence from the eligibility threshold” serves the identification function; “Effect on take-up” can serve the results function. The researcher confirms the function mapping and any rules before adopting them. Retain every required economic argument even when an exemplar omits its section.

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

Use the actual supplied Markdown, Quarto or TeX sources and their authorized structural headings. Review the extracted template with the user: headings, slot order, length guidance, optional sections, check IDs and source references. When an original provides a style convention (for example a numbered section layout), describe the convention in general terms. The template records the structure; omit the article's body, unpublished estimates, author details, private data and identifying anecdotes. Use functional headings in place of unpublished findings or sensitive labels. Set template defaults from the structural conventions and headings.

Save the adopted structural record in the authorized user or project root, with the selected ID and version. List or resolve it again to obtain its digest. Fill the resulting skeleton from the new work's admitted evidence and the intended reader.
