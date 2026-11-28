# Economics Research Skills

Economics Research Skills provides research procedures, economic models, numerical interfaces and academic writing tools.

The shared instructions and tools sync from `econ-project-mini`. Run `make sync` to install the locked Pixi environment and `make exemplars` to restore the writing library from the archive source supplied through `ERS_EXEMPLARS_SOURCE`.

Both hosts register the same four events from `hooks/events.py`. Claude Code reads the project hooks from `.claude/settings.json`. For Codex, run `scripts/setup_ide_mcp.sh --codex-hooks`. The plugin includes its hook registration.

## Start a research task

Open this repository in the selected agent host and start from [AGENTS.md](AGENTS.md). The [operation index](docs/ai/compiled_ai_skills.md) routes the request to economic design, literature, data, writing or review. `project-work` handles requested project contributions, requirements and execution prompts. The conditional [knowledge library](skills/econ-knowledge/SKILL.md) supplies the definitions and models needed by the selected operation.

For a calculation, use the [research execution guide](harness/research.md) to specify its inputs and environment.

The equity workflow connects company disclosures, competition and investment to sustainable cash flow, valuation and an after-tax decision. Its [data procedure](skills/econ-data/references/equity.md) and [economic models](skills/econ-data/references/equity-models.md) define those calculations. For example:

> Retrieve the latest filings for 7203, analyze demand, competition and reinvestment, and calculate a fair share price from net cash and sustainable FCF.

## Connect company data

Use public filings, company disclosures or local inputs with the equity workflow. For a source that requires credentials, configure the endpoint and key in your own client or service. Public sources include [EDINET](https://api.edinet-fsa.go.jp/api/auth/index.aspx?mode=1) and [e-Stat](https://www.e-stat.go.jp/api/).

## Package the plugin

Follow the [plugin publication procedure](docs/ai/plugin-integration.md#publish-the-plugin). Assemble the plugin from tracked source in a disposable staging directory with `scripts/export_project.py --format plugin`. The output contains seven top-level Skill entrances and a shared runtime. The plugin manifests identify the release version.

Keep project data, scientific results, user credentials and saved valuations in the projects or services that own them. [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) records the supplied third-party material.
ERS is distributed under the [MIT License](LICENSE).
