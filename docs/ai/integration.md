# Project integration

`econ-project-mini` owns shared research instructions, tools and the authored economics library. Consult this document for requested distribution, synchronization, configuration, installation or state migration. The active runtime and selected specialist own ordinary research.

## Current research and reading path

[ECONOMIST](../../runtime/ECONOMIST.md) governs research scope, decisions and completion. [WRITING](../../runtime/WRITING.md) governs expression, [TEAM](../../runtime/TEAM.md) governs delegation and resumption, and the [operation index](compiled_ai_skills.md) routes work to the specialist and methods it needs.

## Select complete rule bodies

The economist's procedure owns complete-body consultation, reuse and retrieval commands. `reading_stages` selects explicit sections within the adopted case closure; `all` expands the adopted sections. Operation requests default to entry, while direct rule-ID requests supply the complete dependencies. The compact response contains the required text, complete-body identities and pagination. `--format json` adds selection/source details; `resolve` outputs the adopted rule closure. Registries validate locators and stage declarations.

Known operations go directly to their pending stage. Entry delivers the kernel and later stages omit it; `--restore` delivers it again after context loss, handoff or model change. `--seen BODY_SHA256` remains available for callers that track complete bodies. Use the operation/resource index to select conditions or methods. Schema-3 conditions declare `applies_to`; operation indexes filter them and read/resolve enforce the same applicability. Purpose choices come from operation metadata. Shared scientific methods remain available across specialists; workflow-specific conditions route to their declared owners. Family-wide cases retain complete references; identified methods select individual bodies. At contract, bound method conditions print exact `knowledge.py plan ID --read` commands using the selected layout's reader; follow them before adoption. GitHub project operations select `project_github_operations`.

A deployed snapshot retains registries, reader and selected bodies; `--layout installed` locates it for reading/re-export. Use canonical source to supply any missing snapshot bodies. Distribution selects `distribution_sync`, `distribution_plugin` or `distribution_snapshot` for its actual destination.

Native callbacks reuse complete matching bodies observed in the intact context; new/lost contexts restore original bodies and adopted decisions. Full delivery is the default. Callback reuse requires that evidence. Prior consultation comes from the complete body in context; a hash or receipt locates it. Oversized callback `text` stays in its saved packet with locator/hash and must be opened; delivery events, lifecycle stops and source checks are implemented by the existing adapters.

## Economics knowledge source and retrieval

Run `knowledge.py build` after editing the authored catalog or chapters. Export and synchronization use the saved generation. The [knowledge retrieval procedure](../../skills/econ-knowledge/references/retrieval.md) specifies search, prerequisite bodies, model bindings, caching and acquisition. Plugin runtimes share one collection under `knowledge/references`; executor-free hosts use the installed entrance's pinned references.

## Supplied document defaults

New LaTeX papers use the supplied Econometrica template and its original class, configuration and full-name bibliography style. New slides use the supplied Beamer/metropolis layout, Waseda colors and Harano Aji Japanese setup. Preserve the five supplied files' exact bytes, comments, intended placeholders and license notices. The artifact helper produces Pandoc adapters for Quarto and result-bound LaTeX/PDF generation from these templates.

The shared build helper preloads fontspec for the journal class, processes bibliographies when the auxiliary closure requests citations and restores the preceding PDF on failure. Make and the LaTeX Workshop recipe use that helper; shared editor defaults disable magic-comment compiler selection. Raw registered assets preserve their bytes through source, portable and Skill-bundle generation. Existing research contents, scientific results, bibliographies and private settings keep their ownership.

## Writing and visual source policy

Apply [WRITING](../../runtime/WRITING.md) to every paper, document, slide, Beamer artifact, short passage, label, translation and revision.

The supplied templates and their exact bytes remain intact. When using them, ground the resulting arrangement and visual treatment in inspected real sources and make the adjustments required by the specified medium and template requirements.

## Common core

`econ-project-mini` owns the shared source. Public and private destinations consume the registered common files and retain their own manifests, connections and project data. Account-specific plugin releases and authenticated services belong to the selected private destination. The existing synchronizer stores its machine receipt in `docs/ai/common-core.json`, separately from these operating instructions. It records source and destination identities, the current synchronization source commit and exact managed hashes and modes.

The resource source paths in [resource registry](../../registry/resources.json) define default shared instructions and tools. When the knowledge catalog is shared, the existing exporter's `knowledge_assets(..., source_assets=True)` validates and adds the complete canonical collection: catalog, chapters, unit bodies, domain indexes, semantic views and manifest. Entries marked sync=false remain project-owned. The synchronizer copies the same source-relative paths between repositories; deployment mappings come from the exporter. Each user chooses the source, destinations and paths. Origins are identified by their complete host/owner/repository path. Repositories with separate histories and different owners are supported.

`quality/policy_manifest.json` is generated for its target repository and has `sync=false`. Synchronization validates the resulting resource and operation catalog in memory; the destination's exporter then regenerates the manifest from its actual project context, integration guide and common files. For an earlier receipt that owns this path, release that ownership with `--release quality/policy_manifest.json` while retaining the local file and index. Complete target generation before using its runtime policy. Explicit path selection retains the synchronizer's ownership checks and protects previously released paths.

Compare before applying. For each destination, copy `repository` and `head` from the same `targets[]` row in the comparison. Use its `source_head` for the source. When `source_state` is `working`, also pass the comparison's `common_content_id` with `--expect-source-content`. Commit and push are separate operations.

```sh
SOURCE=/path/to/shared-template
TARGET=/path/to/research-repository

python scripts/sync_common_core.py --source "$SOURCE" --target "$TARGET"

python scripts/sync_common_core.py --source "$SOURCE" --target "$TARGET" --apply \
  --expect-source-head '<source_head from comparison>' \
  --expect-head '<targets[].repository>=<targets[].head>'
# With a working source, add: --expect-source-content '<common_content_id from comparison>'
```

The default is a read-only comparison of the route-derived common paths. Repeat `--target` for multiple destinations or `--path` for an explicit subset. The source and destination roots must be distinct and match their Git origins and pinned HEADs. Keep mini and full dependency definitions, lockfiles and environment settings project-owned; synchronize their common research instructions and code. An explicit request authorizes synchronization.

A first synchronization adopts absent files. Existing files require an explicit `--claim 'HOST/OWNER/REPO:PATH=SHA256:MODE'` using the destination fingerprint reported by comparison. This claim establishes ownership of that particular path at that particular version. The three-way comparison then checks the previous receipt, current destination and new source. Uncommitted, staged and committed custom changes are protected. Use the conflict report to scope resolution. Claim a reviewed current fingerprint for each reported path selected for replacement. Synchronization leaves the index and staging untouched.

Use `--migrate-receipt` to migrate a v1 receipt whose recorded source commit, blob, hash and mode can be verified. Source switching requires a separate reviewed ownership decision. Each v2 receipt records the source identity, input commit, selected hashes and modes, adoption state and destination identity. The same guarded apply migrates an older embedded receipt into the machine JSON and removes its block from this guide and retains the rest. Deleted paths and redundant per-path commit history are omitted after their authorized deletion; current fingerprints retain the ownership baseline. The receipt stores portable identities and credential-free URLs. Project context, integration prose, research records and environment dependencies remain project-owned.

Use `--release PATH` to relinquish receipt ownership while retaining the local file and index. Released paths stay out of subsequent synchronization. Use `--release .codex/config.toml` for local Codex settings or `--release docs/ai/integration.md` to release the local guide from an older receipt. Combine releases with explicit `--path` entries when copying common files in the same operation. Remove public tracking separately with `git rm --cached -- PATH`; keep the runtime file locally and distribute its public example definition. The [configuration examples](config-templates/README.md) are managed common files; runtime MCP configurations and their generation state are local.

Deletions require `--delete PATH` with that source path absent. Moves require `--move OLD=NEW` with source OLD absent and NEW present. Existing destination paths still require their recorded baseline or a matching ownership claim. These operations stay within the explicitly selected paths.

The script checks all destinations before writing. It compares shared source inputs, repository identity and indexes at the start and final publication boundaries; immediately before each write it compares that target's content, index, repository identity and configuration. Previously written targets are checked at the final boundary. Writes use optimistic per-file atomic replacement. It writes receipts after content, verifies the result and on failure rolls back its writes whose bytes still match and preserves concurrent user changes. Exit codes are 0 for equality or successful application, 1 for comparison differences and 2 for a refused or interrupted operation.

Git `core.filemode=false` supports content updates and replay at the existing tracked mode. A mode transition requires `core.filemode=true` in a filesystem that tracks execute bits. The synchronizer refuses that transition and leaves index metadata unchanged.

## Standalone Project snapshots

Run from the extracted source tree. The export uses the local source files independently of Git metadata, installed skills, network access and model execution.

```sh
python scripts/export_project.py --task econ-writing --mode compose --output /tmp/bounded-writing-new
python scripts/export_project.py --task econ-writing --mode compose \
  --condition whole_paper_abstract_introduction_or_section_architecture \
  --support econ-writing:explain --output /tmp/paper-writing-new
python scripts/export_project.py --task econ-edit --output /tmp/revision-new
python scripts/export_project.py --task econ-writing --mode translate \
  --condition example_ja_revision_translation --output /tmp/translation-new
```

`--task` accepts a specialist, operation ID, or compatibility alias. `--mode` selects a specialist mode; the default is declared in registry/operations.json. `econ-assertive` maps to writing/guidance and `econ-edit` or EDIT to writing/revise. `econ-workflow` exports the runtime boundary and asks the current task to identify its specialist owner; `econ-handoff` exports the handoff resources for the existing result owner. Both aliases operate on existing specialists.

The default snapshot packages all registered operations and their required resources when both `--task` and `--skills` are omitted. `--skills` selects the named Skills and all their modes. Activate conditional resources by selecting them. `--support SKILL[:MODE]`, `--condition CONDITION` and `--references RESOURCE_ID` are repeatable. Reference selection also accepts an exact source/deployment path registered in registry/resources.json. Conditions are exact registry identifiers; misspellings fail. The operation registry defines conditions and required rule IDs; the resource registry maps each rule to its section and mandatory dependencies, and maps example IDs to language and function. Check their closure once per content version before rendering. Supplying a required rule requires a section selection with a body. Requested headings select their bodies, descendants and declared section dependencies. Missing required rules identify the rule and originating operation.

Ordinary writing loads ECONOMIST (resource `core`), the required WRITING sections, the chosen writing mode and exactly one selected writing profile. Profile priority is explicit `--style-profile`, adopted project preference, then default-micro. Examples are selected by language/function need. Whole-paper workflows are conditional and absent from a bounded writing snapshot. ECON_INDEX.md is generated from the selected operations; the package carries the indexes for the selected specialists.

Paste PROJECT_INSTRUCTIONS.txt into the Project instruction field and attach the exported files. Use a fresh directory outside the source tree. The exporter validates required files, registered links, aliases, placeholders and the 8,000-character instruction-field limit before publishing the package. Selected references resolve to flat exported aliases. Inactive optional capabilities and examples resolve to OPTIONAL_INPUTS.md. Generated Skill entries and standalone exports recover these references through their registered resource IDs, so a later selected condition restores the corresponding packaged body. Activated mandatory references must point to files inside the package; a missing required rule reports its rule ID and originating operation and prevents publication. Unregistered local references fail.

Working source bytes are supported. Regenerate the local instruction package when needed input versions change.

## Layout and generated index

The canonical source layout is skills/, runtime/, harness/, registry/, profiles/ and references/repository-policy/. The deployment paths in registry/placements.json map these to .agents/skills/, .agents/runtime/, .agents/harness/, .agents/registry/, .agents/profiles/ and repository-root policy pointers. Generate a fresh deployment package with the command below. Each selected resource is written at its declared deployment path, relative links are calculated from its destination, and client entrances are generated for that package. This creates a new package; applying it to an existing project is a separate requested operation. Export an already installed tree with --layout installed; this loads the three registries under .agents/registry/ and each declared deployment path. The exporter takes the layout from its argument.

```sh
python scripts/export_project.py --task econ-writing --mode revise --format deployed --output /tmp/revision-deployed-new
```

Maintenance scripts run from the complete source distribution. They are optional inputs in operation snapshots; explicitly selecting them fails before publishing either format, because their configuration and imports require the complete source layout. The requested local team-state helper is supported separately with its declared runtime dependencies.

Both `--format flat` (the default) and `--format deployed` consume the same resolved operation and section selection. A deployed snapshot retains all three complete registries under `.agents/registry/` and the selected rule bodies. Installed input uses that metadata to locate the retained bodies and rejects a whole-resource retrieval when required sections are absent.

Generate the repository operation index from the same registry:

```sh
python scripts/export_project.py --generate-index docs/ai/compiled_ai_skills.md
```

## Project additions and profiles

The export-project:v1 JSON block in repo_context.md supports version, writing_profile and files. Each file entry contains a repository-relative path and unique flat output filename. The persistent writing_profile can be a registered profile ID or a repository-relative custom profile. --style-profile sets a snapshot-specific override; an absolute custom profile path is also supported. Existing configuration stays as written.

English output uses the [English economics writing profiles](../../profiles/top-five-en/PROFILE.md) and Japanese output the [Japanese economics writing profiles](../../profiles/academic-ja/PROFILE.md). Each profile states the borrowing procedure and the conventions for its language; the identity of each original stays in the private working record.

Use econ-writing:profile (or its econ-style compatibility alias) to create or revise a profile. A profile takes effect when adopted; creating or saving it is separate. A user request to adopt a profile authorizes the persistent preference change.

## Execution and handoff

Select files_calculation_external_or_resume for ordinary execution, resumption_active for saved-state reuse, delegation_active for a worker assignment, and publication_requested for an authorized publication or move. Use econ-handoff for the Handoff section and existing result owner. Use the pending operation's requirements to select other sections. Existing project records remain canonical. Local state is optional; select requested_local_state_helper_operation to package its implementation when needed. An exported state.py requires --root for the actual project root. Helpers package the implementation. Start model and research programs through their execution interfaces.

Use the actual selected generation and synchronization results to establish package and destination behavior. Verify ownership, current source/index versions and rollback through the existing producers and their checks.

### Native configuration dependency and continuation

`delegation_active` and `resumption_active` select the full TEAM contract. `requested_distribution_configuration_or_installation` selects the common distribution contract; select the destination's command section for the actual operation. Select `native_agent_configuration_requested` for native role configuration or template export; it loads TEAM, the five generic and three legacy agent templates, and the Codex example settings. The [configuration commands](config-templates/README.md#native-roles-and-model-selection) export flat aliases or `.codex/agents/` paths through the same resource closure.

TEAM owns assignment and inherited authority; the selected host adapter supplies its native defaults. The exporter preserves executable and data-resource bytes. Configuration files enter the package through the selected installation condition.

Installed-layout export consumes the same deployment mappings and complete registry versions. The [configuration generator](config-templates/README.md#native-roles-and-model-selection) supplies the generic inherited roles, explicit Codex presets and Claude, OpenCode and Gemini adapters from the canonical role templates.

The shared source repositories store the canonical files. Deployments are generated at selected destinations. An explicitly selected research destination can install a generated `.agents` tree. The source policy uses `quality/policy_manifest.json`; the deployed policy uses its registered `.agents/quality/policy_manifest.json` with repository-root deployment paths. Discovery matches the actual policy module against the installed placement before treating the nested registry as a source root. Each layout registers its own resources and policy manifest; a changed resource invalidates the corresponding manifest. Deployment adoption preserves canonical root documents and records the exact adopted bytes through the deployed manifest and source snapshot.

## Distribution contract

For instruction maintenance, edit canonical owners and regenerate affected consumers once.

Consult this section for requested export, installation, synchronization or configuration work. The [operation registry](../../registry/operations.json) defines modes and conditional rule selection, the [resource registry](../../registry/resources.json) defines logical resource IDs and rule dependencies, and the [placement registry](../../registry/placements.json) defines physical locations and export aliases. Use the registered resource IDs and the selected layout when exporting or synchronizing. Consult the relevant command section and its supported options. Compare common inputs once per batch boundary and recheck each destination immediately before writing.

For an operation export, select ECONOMIST (resource `core`), the final operation and its activated support/resources. Select the sections required by those operations. Short prose activates the bounded writing instructions. Check every active mandatory reference inside a standalone package. Request omitted optional capabilities as additional inputs when needed. Remote-repository fetches require explicit authorization. Locate resource paths through the declared placement and export aliases. Check required files, references, unique output names and requested size limits before producing the complete package in a new destination.

A plugin export uses `--format plugin`: native execution retains the runtime root, specialist resources remain in their own Skill, the knowledge collection is outside Skill directories, and project-work exposes common reference views plus one compressed cloud execution runtime. Entrances point directly to each owner's `instructions.md`; open known resources directly. Repository source retains its canonical layout. [Plugin publication](plugin-integration.md#publish-the-plugin) owns the complete package layout, account overlay and update procedure; The economist's procedure owns consultation and bundle acquisition on a Skill-scoped host.

The configuration interface defaults to a diff, changes the explicitly selected clients or adopted project targets, and rejects unrecognized arguments or incompatible modes before writing. Load every selected destination and required input, then assemble all intended changes. An explicit devcontainer selection activates its update. Identify relative paths from the command's declared project root.

Dev-container startup runs `bash scripts/setup_ide_mcp.sh --write --client codex --codex-hooks` after dependency synchronization. This writes project `.codex/hooks.json` and `.agents/state/mcp-generated.json`, initializes `.codex/config.toml` at an empty destination and retains its existing settings. The generator loads that configuration to check the hook layer. Lifecycle execution writes session data under `.agents/state/codex-hooks`. Existing model/provider settings and unrelated hook entries retain their ownership. Native trust controls govern hook activation.

For each generated setting, compare the previous generated content, current content and proposed content. Update settings whose current values match their previous generated values. Preserve manual changes and mark the item manually owned. Recheck content immediately before applying and preserve detected concurrent changes. The helper uses per-file atomic replacement with optimistic rereads. Coordinate other writers across the interval between the final file inspection and replacement. For a caught multi-file write failure, roll back content whose current bytes still match this operation's writes. A process crash requires inspection of the actual destinations before resumption. Preserve entries identified by legacy name records until content ownership is established.

Use references to secrets in the existing environment or approved storage. Required configuration or installation failures must propagate as failures with the affected targets. Preserve successful work, diagnose failed items and retry the affected operation. Report the returned statuses; a successful operation result comes from the operation's response.


## State migration

The user or runtime supplies explicit capacity, depth or attempt limits. Migration preserves saved outputs, bound check receipts, usage, holds and limit provenance. For a legacy task with missing declared deliverables, recover the request and register its requirements with set-contract. Previously completed tasks with a missing completion contract become blocked while their results remain saved. Migration assigns a legacy hold ID to permission/user-hold reasons with a missing identifier. Perform missing required operations against preserved current results; migration keeps calculations as saved.


An old evaluating state maps to running; interrupted maps to blocked with blocked_reason=interrupted. Schema-v4 migration preserves outputs, check receipts, authority, holds, attempt counts and usage. Where recorded consumed inputs identify one parent output unambiguously, migrate to that explicit consumes edge. Retain ambiguous legacy dependency sets intact as compatibility groups until the next relevant operation establishes the input contract. Migration keeps numerical results and completed stages.
