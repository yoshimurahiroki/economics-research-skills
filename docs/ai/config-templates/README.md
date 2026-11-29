# Local IDE configuration

## Light environment

Literature search and intake, knowledge search, prose checks and the hooks run in the `light` Pixi environment. Install it with `pixi install --locked -e light` and call a script with `pixi run -e light python <script>`; the devcontainer installs it by default. `bash .devcontainer/setup-environment.sh --full` (or `make sync`) installs the full environment for estimation, R and typesetting, and registers the kernels. MCP servers follow the defaults of `scripts/setup_ide_mcp.sh` in both cases: an environment variable enables each server, and the preview selects the clients that have a settings target.

## Native Codex hooks

Codex registers SessionStart, UserPromptSubmit, PreToolUse and Stop from the table in `hooks/events.py`, the same table that generates the Claude registrations. Research agents receive the economist's procedure and finish with a completed worksheet. Missing worksheet entries trigger at most three completion requests. Economic and writing reviews precede the first answer. The coordinator role handles harness work directly through `ERS_HARNESS_ROLE` or local `.codex/harness-role`.

The PreToolUse matcher covers Write, Edit, MultiEdit, NotebookEdit and apply_patch on both hosts. It checks the worksheet before an edit, and Stop repeats the same check at completion. Updating an owned configuration removes its retired handlers while preserving unrelated hooks.

Preview, write and check the existing lifecycle handlers at project scope:

```sh
bash scripts/setup_ide_mcp.sh --codex-hooks --client codex
bash scripts/setup_ide_mcp.sh --codex-hooks --client codex --write
bash scripts/setup_ide_mcp.sh --codex-hooks --client codex --check
```

Add `--scope user` to use `CODEX_HOME`, or `~/.codex` when unset. Both scopes preserve unrelated configuration and use the existing atomic plan and ownership record. The command refuses conflicting edited handlers or inline hooks at the same configuration layer. Installation leaves trust pending for review and approval through the native Codex controls. The existing plugin uses its packaged hook definition independently. Work cloud and Chat use their supported Skill and context paths for activation.

The [state manual](../../../harness/state.md#governing-context) defines callback restoration, saved-packet retrieval and resumption. [ECONOMIST](../../../runtime/ECONOMIST.md) defines what the task consults and who owns each operation. Keep the native trust controls, standard automatic compaction and stable instruction and tool ordering.

The guarded GitHub branch-update and plugin-update connectors use registered call schemas and exact object targets. When optional task state or a completion contract is bound, it checks the corresponding required action, external target, authority and holds. The binding requires registered call schemas and inspectable wrapper code to find calls. Native execution and destination owners retain their authorization checks.

<a id="native-sol-luna-and-astra"></a>

## Native roles and model selection

[TEAM](../../../runtime/TEAM.md#native-model-roles) owns role assignment and inherited authority. Five native templates carry its input, operation and return steps into each host.

1. **Assignment → role.** Consult `runtime/TEAM.md` with `cat runtime/TEAM.md`. Carry the adopted economic frame, fixed specification, sources, write scope and completion criterion into the selected role. Launch `reviewer` for the existing once-per-turn Stop request or an explicit user review assignment, with fresh bounded context.
2. **Role → launch fields.** The five public Codex role templates inherit the host's model and effort. Use supported native fields for an explicit selection. Preserve tighter host and user choices.
3. **Report → parent.** Retain the requested settings and actual returned identity with the artifact and verification. The parent uses the returned work to complete the requested result under TEAM; model labels locate assignments.

Preview, apply and check the existing native configuration workflow:

```sh
bash scripts/setup_ide_mcp.sh --agent-team --client codex
bash scripts/setup_ide_mcp.sh --agent-team --client codex --write
bash scripts/setup_ide_mcp.sh --agent-team --client codex --check
```

`--codex-team` remains a compatibility spelling. Ordinary setup preserves primary model, provider, login, effort and explicit subagent defaults. It installs `.codex/agents/{lead,implementer,retriever,specialist,reviewer}.toml` and any private Codex presets present in the source tree. Select the OpenAI preset to apply the settings provided by a template.

```sh
bash scripts/setup_ide_mcp.sh --agent-team --client codex --openai-preset --write
```

The default OpenAI template specifies ChatGPT login and leaves the model and effort to the client. Set `ERS_CODEX_TEAM_TEMPLATE` to a local TOML template to supply model and effort settings with `--openai-preset`. Use the example's structure for the template. Project setup preserves the project provider assignment. User-scope preset setup uses the template's provider when supplied. A conflicting user-owned value preserves the whole configuration before writes. Use the same preset and template when you preview, apply and check a configuration.

The standard template requests four child slots and a delegation depth of two. Setup fills missing limits from the template and preserves existing limits, with the legacy `max_threads` spelling and V2's parent-inclusive session capacity. Earlier installations that specify one child retain that setting; edit the existing limit to use more slots. The host determines the available slots. Run independent assignments, improvement evaluations among them, concurrently under TEAM; order operations that share a write scope or depend on earlier results. Model and role changes preserve provider, permission and unrelated configuration.

Codex CLI and IDE use `CODEX_HOME`, otherwise `~/.codex`, for user configuration. Trusted project configuration layers the repository's settings over that setup. The existing generator supports user installation through `--scope user`; its generated-content ownership, conflict checks, atomic writes and rollback apply at the selected scope. Existing MCP declarations and unrelated model/permission settings retain their ownership.

Claude Code, OpenCode and Gemini CLI native adapters use the same five generic source templates through the existing generator:

```sh
bash scripts/setup_ide_mcp.sh --agent-team --client claude --write
bash scripts/setup_ide_mcp.sh --agent-team --client opencode --write
bash scripts/setup_ide_mcp.sh --agent-team --client gemini --write
```

Claude files are `.claude/agents/*.md` with native `name`, `description` and `model: inherit`; tool settings are omitted to retain host tools. OpenCode files are `.opencode/agents/*.md` with `mode: subagent`, native descriptions and inherited models. Use each host's supported per-role model field for an explicit selection. These operations generate native adapters and preserve MCP configurations. Gemini files are `.gemini/agents/*.md` with native names and descriptions and inherited models and tools. Its documented recursion protection prevents subagents from invoking other subagents, so they report that dependency to the parent lead for reassignment. Use the same fallback on hosts with single-level delegation. Other hosts use TEAM and their existing documented delegation and model controls.

Select `native_agent_configuration_requested` when configuring native agent roles or exporting their templates:

```sh
python scripts/export_project.py --task econ-data \
  --condition native_agent_configuration_requested \
  --format flat --output /tmp/native-team-flat-new
python scripts/export_project.py --task econ-data \
  --condition native_agent_configuration_requested \
  --format deployed --output /tmp/native-team-deployed-new
```

Flat output names role templates with the `CODEX_AGENT_` prefix and stores the client settings in `CONFIG_codex.example.toml`. Deployed output maps role templates to `.codex/agents/`. The complete source distribution supplies the configuration generator. Every child inherits its parent's permissions, provider and source access. The parent's authority bounds every role choice.

ChatGPT Work uses its exposed native schema: fresh `fork_turns="none"` with the necessary brief, and omitted model/effort fields for inheritance or supported explicit overrides when selected. The inspected CLI V1 spells fresh context `fork_context=false`; CLI V2 uses `fork_turns="none"`. Work configuration uses its native controls. A fixed primary can retain one lead for substantive work while it handles transport; count that lead among the shared worker slots.

## Preview and selected application

Python 3.11+ is required. Run `bash scripts/setup_ide_mcp.sh` for a read-only structural diff. It previews the registered clients whose destination exists, names each skipped destination (a devcontainer missing `settings.mcpServers`, for example) and exits 0; it also exits 0 with a message when every destination is absent. The usual order is one preview, one `--write` with explicit clients, then one `--check`; a live service is attached in the client as its own step. The diff displays structure and masks values. Select narrower targets with repeated `--client`, for example:

```sh
bash scripts/setup_ide_mcp.sh --client cursor --client codex
bash scripts/setup_ide_mcp.sh --write --client cursor --client codex
bash scripts/setup_ide_mcp.sh --check --client cursor --client codex
```

`--write` always requires explicit client selection; `--codex-hooks` selects `--client codex` when the client is left unspecified. `--check` exits with code 1 for differences, 0 for a match. `--print` previews generated MCP JSON. Select one mode per invocation. Unrecognized arguments exits with code 2 before writes. The client names and paths come from `registry/placements.json`, through the shared registry loader's `placements.configuration.configuration_clients`. Paths resolve against this project root, regardless of the caller's working directory. A selected devcontainer must already exist and contain a customization's `settings.mcpServers` object. All selected targets, enabled integrations, and ownership state are parsed before application.

## Ownership, recovery, and credentials

The generator uses `.agents/state/mcp-generated.json` to track managed settings. Follow the [integration instructions](../integration.md#distribution-contract) for ownership, interrupted writes and recovery.

Runtime configuration and ownership state stay local and ignored. Generated credentials remain environment or secret-store references. Optional integrations are enabled by `BRAVE_API_KEY`, `EXA_API_KEY`, `GITHUB_PERSONAL_ACCESS_TOKEN`, `DATABASE_URL`, `ENABLE_GOOGLE_DRIVE_MCP=1`, or `ENABLE_CONTEXT_MCP=1`. An enabled integration whose key, `secrets/credentials.json` or local executable is absent is skipped with a notice on stderr, and the other servers are generated. The generator retains references to environment secrets. Use public endpoints and placeholder values in public examples.

Economics Checked Artifacts requires a configured server. Enable it with both `ENABLE_ECONOMICS_CHECKED_MCP=1` and `ECONOMICS_CHECKED_MCP_URL`, selecting Git-ignored local clients. See [private endpoint setup](../integration.md#checked-artifacts-endpoint-setup). The generator produces connection configuration. The client handles authentication and data submission.

### Codex user configuration

For a personal MCP connection, use `config.toml` under `CODEX_HOME` (default `~/.codex`). Add the service under `[mcp_servers.SERVER_NAME]` and set `url` to its HTTPS endpoint. Keep credentials in the client’s credential store.

## Extensions and scoped context

`bash scripts/setup_extensions.sh --client code` previews extensions. Add `--write` to install for that selected CLI. Supported clients are `code`, `cursor`, `code-insiders`, `agy-ide`, and `antigravity-ide`. The helper loads the canonical `.vscode/extensions.json`; `bash scripts/setup_extensions.sh --sync` generates the two hosts' devcontainer extension lists. Installation skips installed IDs, aggregates failed IDs, and exits with status nonzero on a required listing, parse, or installation failure. The selected IDE owns the entire installation attempt.

`bash scripts/pack_context.sh --output /tmp/fresh-context.txt runtime/ECONOMIST.md skills/econ-data/SKILL.md` packs the explicitly selected local paths. The output must be fresh and outside the project. Packing runs locally with the supplied script. Packing skips secret directories, environment files, local IDE configuration directories, state stores, credential/key files, and binary databases. Direct selection of any such path fails. Broad explicitly selected directories still require the caller to know their contents: filename filters leave ordinary source contents intact, so inspect selected files for embedded secrets. Select the smallest relevant paths.

## Native delegation limits

Use native ChatGPT Work controls for its configuration. Local legacy role presets remain in [configuration](#native-roles-and-model-selection).

Preserve a bridge lead's observed identity and count it in capacity when a host route requires one.

Normally allow two delegation edges within the host's shared capacity. Count waiting parents and bridges and reserve room for a necessary descendant.
