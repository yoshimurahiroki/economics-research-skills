# Local checks and snapshots

`local_checks.py` supplies UTF-8 text scanning, JSON loading, exact hashes, safe relative paths and atomic storage to the existing task and research owners.

## Text scanning

Run `python harness/local_checks.py scan-text --input answer.md --dictionary quality/slop_rules.json --inspect` to list matches and advisory findings. Each match reports its action, input hash, rule ID, character spans and original source coordinates. The scanner uses NFKC/casefold with source, rendered-label and whitespace views. It uses the canonical Markdown parser, preserves positions across HTML entities and TeX arguments, and detects English word boundaries next to other scripts. `--require-clean` exits with status 1 for counted matches. The scanner reports `semantic_review: not-performed`. Use [WRITING](../runtime/WRITING.md) for activation and judgments about meaning and rhetoric.

## Input and storage

Reject duplicate JSON keys, nonfinite JSON, nonregular files, symlinks and unsafe output paths. Follow the [reproduction procedure](research.md#package-and-reproduce-a-completed-research-result) to verify and publish a package to a fresh destination.
