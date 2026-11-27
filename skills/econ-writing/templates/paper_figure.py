#!/usr/bin/env python3
"""Draw economics paper figures from saved level and log results.

Input CSV or TSV columns: scale, x, series, estimate, ci_low, ci_high.
Supply both scales, English display labels and the saved interval endpoints.

    python paper_figure.py results.tsv --output figures/event \
        --interval-label "95% simultaneous CI"
"""
import argparse
import csv
import math
import re
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D


_COLUMNS = ("scale", "x", "series", "estimate", "ci_low", "ci_high")
_SCALES = ("level", "log")
_STYLES = ("-", "--", "-.", ":")
_MARKERS = ("o", "s", "^", "D", "v", "P", "X")
_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff\uff66-\uff9f]")


def _label(value, name):
    if (not isinstance(value, str) or not value.strip() or _CJK.search(value)
            or "\n" in value or "\r" in value):
        raise ValueError(f"{name}: supply a nonempty English display label")
    return value.strip()


def _number(value, name):
    try:
        result = float(value)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{name}: expected a finite number") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name}: expected a finite number")
    return result


def _read_results(source):
    source = Path(source)
    delimiter = {".csv": ",", ".tsv": "\t"}.get(source.suffix.lower())
    if delimiter is None:
        raise ValueError("Input format: CSV (.csv) or TSV (.tsv)")
    groups = {scale: {} for scale in _SCALES}
    series_names = []
    seen = set()
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=delimiter, strict=True)
        fields = reader.fieldnames or []
        if len(set(fields)) != len(fields) or not set(_COLUMNS).issubset(fields):
            raise ValueError(f"Input columns required: {', '.join(_COLUMNS)}")
        for row in reader:
            prefix = f"Row {reader.line_num}"
            if None in row or any(row[column] is None for column in _COLUMNS):
                raise ValueError(f"{prefix}: invalid number of columns")
            scale = row["scale"].strip()
            if scale not in _SCALES:
                raise ValueError(f"{prefix}: scale must be level or log")
            x = _number(row["x"], f"{prefix} x")
            series = _label(row["series"], f"{prefix} series")
            estimate = (_number(row["estimate"], f"{prefix} estimate")
                        if row["estimate"].strip() else None)
            lo, hi = row["ci_low"].strip(), row["ci_high"].strip()
            if bool(lo) != bool(hi):
                raise ValueError(f"{prefix}: supply both interval endpoints or two blank cells")
            if lo:
                if estimate is None:
                    raise ValueError(f"{prefix}: precision requires an estimate")
                lo = _number(lo, f"{prefix} ci_low")
                hi = _number(hi, f"{prefix} ci_high")
                if lo > hi:
                    raise ValueError(f"{prefix}: ci_low exceeds ci_high")
            else:
                lo = hi = None
            key = scale, series, x
            if key in seen:
                raise ValueError(f"{prefix}: duplicate coordinate {key}")
            seen.add(key)
            if series not in series_names:
                series_names.append(series)
            groups[scale].setdefault(series, []).append((x, estimate, lo, hi))
    if not all(groups.values()):
        raise ValueError("Input must contain both level and log results")
    return groups, series_names


def _style(index):
    return {
        "color": "black",
        "linestyle": _STYLES[index % len(_STYLES)],
        "marker": _MARKERS[index % len(_MARKERS)],
        "markerfacecolor": "white",
        "markeredgecolor": "black",
        "linewidth": 1.15,
        "markersize": 4,
    }


def build_figure(source, *, kind="event-study", xlabel=None, level_label="Level",
                 log_label="Log", interval_label="Confidence interval", event_time=None):
    """Return a two-panel Figure containing the recorded estimates and intervals."""
    if kind not in ("event-study", "group-trends"):
        raise ValueError("kind must be event-study or group-trends")
    if xlabel is None:
        xlabel = "Event time" if kind == "event-study" else "Year"
    xlabel = _label(xlabel, "x axis")
    level_label = _label(level_label, "level axis")
    log_label = _label(log_label, "log axis")
    interval_label = _label(interval_label, "interval")
    if kind == "event-study" and event_time is None:
        event_time = 0
    if event_time is not None:
        event_time = _number(event_time, "event time")

    groups, series_names = _read_results(source)
    styles = {series: _style(i) for i, series in enumerate(series_names)}
    figure = Figure(figsize=(7.2, 3.5), layout="constrained", facecolor="white")
    FigureCanvasAgg(figure)
    axes = figure.subplots(1, 2, sharex=True)
    interval_present = False
    for ax, scale, ylabel in zip(axes, _SCALES, (level_label, log_label)):
        ax.set_title("(a) Level" if scale == "level" else "(b) Log", loc="left", fontsize=10)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(direction="out", labelsize=9)
        if kind == "event-study":
            ax.axhline(0, color="0.45", linestyle="-", linewidth=0.7, zorder=0)
        if event_time is not None:
            ax.axvline(event_time, color="0.45", linestyle="--", linewidth=0.7, zorder=0)
        for series in series_names:
            if series not in groups[scale]:
                continue
            rows = sorted(groups[scale][series])
            with_ci = [(x, lo, hi) for x, _, lo, hi in rows if lo is not None]
            if with_ci:
                x, lo, hi = zip(*with_ci)
                # Draw saved endpoints directly; percentile intervals can lie on one side of the estimate.
                ax.vlines(x, lo, hi, color="black", linewidth=0.8, zorder=1,
                          label="_nolegend_")
                interval_present = True
            ax.plot([row[0] for row in rows],
                    [row[1] if row[1] is not None else math.nan for row in rows],
                    **styles[series], label=series, zorder=2)
    handles = [Line2D([], [], **styles[series], label=series) for series in series_names]
    if interval_present:
        handles.append(Line2D([], [], color="black", marker="|", linestyle="None",
                              markersize=10, label=interval_label))
    figure.legend(handles=handles, loc="outside lower center", frameon=False,
                  ncols=min(4, len(handles)), fontsize=9)
    return figure


def render_figure(source, output_prefix, **kwargs):
    """Write the same Figure to PREFIX.pdf and PREFIX.png; return both paths."""
    figure = build_figure(source, **kwargs)
    pdf = Path(f"{output_prefix}.pdf")
    png = Path(f"{output_prefix}.png")
    pdf.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(pdf)
    figure.savefig(png, dpi=300)
    return pdf, png


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Saved CSV or TSV results")
    parser.add_argument("--output", type=Path, required=True, help="Output prefix")
    parser.add_argument("--kind", choices=("event-study", "group-trends"), default="event-study")
    parser.add_argument("--xlabel")
    parser.add_argument("--level-label", default="Level")
    parser.add_argument("--log-label", default="Log")
    parser.add_argument("--interval-label", default="Confidence interval")
    parser.add_argument("--event-time", type=float)
    args = parser.parse_args(argv)
    try:
        render_figure(args.input, args.output, kind=args.kind, xlabel=args.xlabel,
                      level_label=args.level_label, log_label=args.log_label,
                      interval_label=args.interval_label, event_time=args.event_time)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
