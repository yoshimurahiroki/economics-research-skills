#!/usr/bin/env python3
"""Render an economics results table from one saved CSV or TSV file."""

import argparse
import csv
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path


FIELDS = ("term", "model", "estimate", "se", "ci_low", "ci_high", "n", "baseline_mean")
# English exhibit text can carry accented names and mathematical symbols.
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff\uff66-\uff9f]")


def _label(value, name):
    value = value.strip()
    if not value or CJK.search(value) or "\n" in value or "\r" in value:
        raise ValueError(f"{name}: supply a nonempty one-line English label")
    return value


def _number(value, name):
    if not value.strip():
        return None
    try:
        number = Decimal(value.strip())
    except InvalidOperation as exc:
        raise ValueError(f"{name}: expected a finite number") from exc
    if not number.is_finite():
        raise ValueError(f"{name}: expected a finite number")
    return number


def _read(source):
    source = Path(source)
    suffix = source.suffix.lower()
    if suffix not in {".csv", ".tsv"}:
        raise ValueError("input must be a CSV or TSV file")
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t" if suffix == ".tsv" else ",", strict=True)
        names = reader.fieldnames or []
        if len(names) != len(set(names)) or not set(FIELDS).issubset(names):
            raise ValueError(f"input columns must include {', '.join(FIELDS)} exactly once")

        rows = {}
        terms, models = [], []
        metadata = {}
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"row {reader.line_num}: unequal number of columns")
            term = _label(row["term"], f"row {reader.line_num} term")
            model = _label(row["model"], f"row {reader.line_num} model")
            key = (term, model)
            if key in rows:
                raise ValueError(f"duplicate term/model: {term!r}, {model!r}")
            values = {
                field: _number(row[field], f"row {reader.line_num} {field}")
                for field in FIELDS[2:]
            }
            estimate, se, low, high, n, baseline = (values[field] for field in FIELDS[2:])
            if se is not None and se < 0:
                raise ValueError(f"row {reader.line_num}: negative standard error")
            if (low is None) != (high is None) or (low is not None and low > high):
                raise ValueError(f"row {reader.line_num}: invalid confidence interval")
            if estimate is None and (se is not None or low is not None):
                raise ValueError(f"row {reader.line_num}: precision requires an estimate")
            if n is not None and (n < 0 or n != n.to_integral_value()):
                raise ValueError(f"row {reader.line_num}: n must be a nonnegative integer")

            if term not in terms:
                terms.append(term)
            if model not in models:
                models.append(model)
                metadata[model] = {"n": None, "baseline_mean": None}
            for field, value in (("n", n), ("baseline_mean", baseline)):
                previous = metadata[model][field]
                if value is not None:
                    if previous is not None and previous != value:
                        raise ValueError(f"model {model!r}: inconsistent {field}")
                    metadata[model][field] = value
            rows[key] = values

    if not rows:
        raise ValueError("input must contain at least one results row")
    return terms, models, rows, metadata


def _format(number, digits):
    return "" if number is None else f"{number:.{digits}f}"


def _table_rows(terms, models, data, metadata, digits, interval_label):
    body = []
    standard_errors = False
    for term in terms:
        records = [data.get((term, model), {}) for model in models]
        body.append((term, [_format(row.get("estimate"), digits) for row in records]))
        if any(row.get("se") is not None for row in records):
            standard_errors = True
            body.append(("", [
                f"({_format(row['se'], digits)})" if row.get("se") is not None else ""
                for row in records
            ]))
        if any(row.get("ci_low") is not None for row in records):
            body.append((interval_label, [
                f"[{_format(row['ci_low'], digits)}, {_format(row['ci_high'], digits)}]"
                if row.get("ci_low") is not None else ""
                for row in records
            ]))

    footer = []
    if any(metadata[model]["n"] is not None for model in models):
        footer.append(("Observations", [
            "" if metadata[model]["n"] is None else f"{int(metadata[model]['n']):,}"
            for model in models
        ]))
    if any(metadata[model]["baseline_mean"] is not None for model in models):
        footer.append(("Baseline mean", [
            _format(metadata[model]["baseline_mean"], digits) for model in models
        ]))
    return body, footer, standard_errors


def _markdown(value):
    """Escape literal exhibit labels in Markdown text and table cells."""
    value = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\|*`_\[\]$])", r"\\\1", value)


def _latex(value):
    """Escape literal labels for a LaTeX text-mode cell."""
    return value.translate(str.maketrans({
        "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "&": r"\&",
        "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "^": r"\textasciicircum{}",
        "~": r"\textasciitilde{}", "<": r"\textless{}", ">": r"\textgreater{}",
    }))


def _markdown_table(caption, models, body, footer, notes):
    def row(label, values):
        return "| " + " | ".join([_markdown(label), *values]) + " |"

    lines = [
        f"**{_markdown(caption)}**", "",
        row("Term", [_markdown(model) for model in models]),
        "| :--- |" + " ---: |" * len(models),
    ]
    lines.extend(row(label, values) for label, values in body + footer)
    if notes:
        lines.extend(("", "**Notes:** " + " ".join(map(_markdown, notes))))
    return "\n".join(lines) + "\n"


def _latex_table(caption, models, body, footer, notes):
    def row(label, values):
        return " & ".join([_latex(label), *values]) + r" \\"

    lines = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{" + _latex(caption) + "}",
        r"\begin{tabular}{l" + "r" * len(models) + "}",
        r"\toprule",
        row("Term", [_latex(model) for model in models]),
        r"\midrule",
    ]
    lines.extend(row(label, values) for label, values in body)
    if footer:
        lines.append(r"\midrule")
        lines.extend(row(label, values) for label, values in footer)
    lines.extend((r"\bottomrule", r"\end{tabular}"))
    if notes:
        lines.extend((
            r"\par\smallskip",
            r"\begin{minipage}{\linewidth}\footnotesize",
            r"\textit{Notes:} " + " ".join(map(_latex, notes)),
            r"\end{minipage}",
        ))
    lines.append(r"\end{table}")
    return "\n".join(lines) + "\n"


def render_table(source, output_prefix, *, caption="Estimates", notes=(), digits=3,
                 interval_label="Confidence interval"):
    """Write PREFIX.md and PREFIX.tex (requires booktabs); return both paths.

    The input carries saved point estimates, standard errors, interval endpoints
    and model-level summaries. Blank numeric cells stay blank. Both renderers
    consume the same ordered and formatted data.
    """
    if isinstance(digits, bool) or not isinstance(digits, int) or digits < 0:
        raise ValueError("digits must be a nonnegative integer")
    caption = _label(caption, "caption")
    interval_label = _label(interval_label, "interval label")
    if isinstance(notes, str):
        notes = (notes,)
    notes = [_label(note, "note") for note in notes]

    terms, models, data, metadata = _read(source)
    body, footer, standard_errors = _table_rows(terms, models, data, metadata, digits, interval_label)
    if standard_errors:
        notes.insert(0, "Standard errors in parentheses.")

    markdown = Path(f"{output_prefix}.md")
    latex = Path(f"{output_prefix}.tex")
    markdown.parent.mkdir(parents=True, exist_ok=True)
    markdown.write_text(_markdown_table(caption, models, body, footer, notes), encoding="utf-8")
    latex.write_text(_latex_table(caption, models, body, footer, notes), encoding="utf-8")
    return markdown, latex


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Saved CSV or TSV result")
    parser.add_argument("--output", required=True, help="Output path prefix")
    parser.add_argument("--caption", default="Estimates")
    parser.add_argument("--note", action="append", default=[], help="Table note; repeat for multiple notes")
    parser.add_argument("--digits", type=int, default=3)
    parser.add_argument("--interval-label", default="Confidence interval")
    args = parser.parse_args(argv)
    try:
        render_table(args.source, args.output, caption=args.caption, notes=args.note,
                     digits=args.digits, interval_label=args.interval_label)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
