# Economics Research Skills

Economics Research Skills provides research procedures, economic models, numerical interfaces and academic writing tools.

## Set up

Each path below starts a research task in a few commands. Hooks on both hosts come from the table in `hooks/events.py`.

**Native plugin.** Build once, then load the output directory in the host.

```sh
python scripts/export_project.py --format plugin --output /tmp/ers-release-new
claude --plugin-dir /tmp/ers-release-new
```

Codex reads the same directory through `.codex-plugin/plugin.json`. The plugin carries its hook registration.

**Claude Code.** Open this repository. `.claude/settings.json` registers the hooks. Run `bash scripts/setup_ide_mcp.sh --write --client claude` only to add optional MCP servers.

**Codex.** Open this repository and run `bash scripts/setup_ide_mcp.sh --codex-hooks --write`. Approve the hooks through the Codex trust controls.

**Manual use.** Read [AGENTS.md](AGENTS.md), pick the operation in the [operation index](docs/ai/compiled_ai_skills.md), and paste its text into any chat. For a Project instruction package, run `python scripts/export_project.py --task econ-writing --mode compose --output /tmp/project-new` and attach the output.

**Light start.** Literature search and intake, knowledge search, prose checks and the hooks run in the `light` Pixi environment (about 0.8 GB, 48 locked packages). Run `pixi install --locked -e light`, then call scripts with `pixi run -e light python <script>`. The devcontainer installs it by default.

`make sync` installs the locked full Pixi environment for estimation and typesetting (`bash .devcontainer/setup-environment.sh --full` also registers the kernels). `make exemplars` restores the writing library from the archive source in `ERS_EXEMPLARS_SOURCE`. [Configuration commands](docs/ai/config-templates/README.md) cover roles, MCP servers and extensions.

## Start a research task

Open this repository in the selected agent host and start from [AGENTS.md](AGENTS.md). The [operation index](docs/ai/compiled_ai_skills.md) routes the request to economic design, literature, data, writing or review. `project-work` handles requested project contributions, requirements and execution prompts. The conditional [knowledge library](skills/econ-knowledge/SKILL.md) supplies the definitions and models needed by the selected operation.

For a calculation, use the [research execution guide](harness/research.md) to specify its inputs and environment.

The equity workflow connects company disclosures, competition and investment to sustainable cash flow, valuation and an after-tax decision. Its [data procedure](skills/econ-data/references/equity.md) and [economic models](skills/econ-data/references/equity-models.md) define those calculations. For example:

> Retrieve the latest filings for 7203, analyze demand, competition and reinvestment, and calculate a fair share price from net cash and sustainable FCF.

## Connect company data

Use public filings, company disclosures or local inputs with the equity workflow. For a source that requires credentials, configure the endpoint and key in your own client or service. Public sources include [EDINET](https://api.edinet-fsa.go.jp/api/auth/index.aspx?mode=1) and [e-Stat](https://www.e-stat.go.jp/api/).

## Package the plugin

The [plugin publication procedure](docs/ai/integration.md#plugin-publication) covers the build, the account release and authentication. `registry/plugin_identity.json` is the one source for the plugin name, version and description in both manifests. The package contains seven top-level Skill entrances and a shared runtime.

Keep project data, scientific results, user credentials and saved valuations in the projects or services that own them. [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) records the supplied third-party material.
ERS is distributed under the [MIT License](LICENSE).
