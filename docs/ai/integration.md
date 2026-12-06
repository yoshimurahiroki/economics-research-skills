# Project integration

<!-- BEGIN GENERATED CONTENTS -->
Contents. Print one section with `python3 harness/doc_section.py docs/ai/integration.md SECTION` (its number or title).

- Current research and reading path
- Select complete rule bodies
- Economics knowledge source and retrieval
- Supplied document defaults
- Writing and visual source policy
- Common core
- Standalone Project snapshots
- Layout and generated index
- Project additions and profiles
- Execution and handoff
- Distribution contract
- Plugin publication
- State migration
<!-- END GENERATED CONTENTS -->

`econ-project-mini` owns shared research instructions, tools and the authored economics library. Consult this document for requested distribution, synchronization, configuration, installation or state migration. The active runtime and selected specialist own ordinary research.

## Current research and reading path

[ECONOMIST](../../runtime/ECONOMIST.md) governs research scope, decisions and completion. [WRITING](../../runtime/WRITING.md) governs expression, [TEAM](../../runtime/TEAM.md) governs delegation and resumption, and the [operation index](compiled_ai_skills.md) routes work to the specialist and methods it needs.

## Select complete rule bodies

The economist's procedure owns complete-body consultation, reuse and retrieval commands. `reading_stages` selects explicit sections within the adopted case closure; `all` expands the adopted sections. Operation requests default to entry, while direct rule-ID requests supply the complete dependencies. The compact response contains the required text, complete-body identities and pagination. `--format json` adds selection/source details; `resolve` outputs the adopted rule closure. Registries validate locators and stage declarations.

Known operations go directly to their pending stage. Entry delivers the kernel and later stages omit it; `--restore` delivers it again after context loss, handoff or model change. `--seen BODY_SHA256` remains available for callers that track complete bodies. Use the operation/resource index to select conditions or methods. Schema-3 conditions declare `applies_to`; operation indexes filter them and read/resolve enforce the same applicability. Purpose choices come from operation metadata. Shared scientific methods remain available across specialists; workflow-specific conditions route to their declared owners. Family-wide cases retain complete references; identified methods select individual bodies. At contract, bound method conditions print exact `knowledge.py plan ID --read` commands using the selected layout's reader; follow them before adoption. GitHub project operations select `project_github_operations`.

A deployed snapshot retains registries, reader and selected bodies; `--layout installed` locates it for reading. Use canonical source to supply any missing snapshot bodies. Distribution selects `distribution_sync`, `distribution_plugin` or `distribution_snapshot` for its actual destination.

Native callbacks reuse complete matching bodies observed in the intact context; new/lost contexts restore original bodies and adopted decisions. Full delivery is the default. Callback reuse requires that evidence. Prior consultation comes from the complete body in context; a hash or receipt locates it. Oversized callback `text` stays in its saved packet with locator/hash and must be opened; delivery events, lifecycle stops and source checks are implemented by the existing adapters.

## Economics knowledge source and retrieval

Run `knowledge.py build` after editing the authored catalog or chapters. The tracked generation stays in version control because the distribution and plugin generation read it, and `knowledge.py check` confirms it equals the build output. Export and synchronization use the saved generation. The [knowledge retrieval procedure](../../skills/econ-knowledge/references/retrieval.md) specifies search, prerequisite bodies, model bindings, caching and acquisition. Plugin runtimes share one collection under `knowledge/references`; executor-free hosts use the installed entrance's pinned references.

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

The canonical source layout is skills/, runtime/, harness/, registry/, profiles/ and references/repository-policy/. The deployment paths in registry/placements.json map these to .agents/skills/, .agents/runtime/, .agents/harness/, .agents/registry/, .agents/profiles/ and repository-root policy pointers. Generate a fresh deployment package with the command below. Each selected resource is written at its declared deployment path, relative links are calculated from its destination, and client entrances are generated for that package. This creates a new package; applying it to an existing project is a separate requested operation.

```sh
python scripts/export_project.py --task econ-writing --mode revise --format deployed --output /tmp/revision-deployed-new
```

Maintenance scripts run from the complete source distribution. They are optional inputs in operation snapshots; explicitly selecting them fails before publishing either format, because their configuration and imports require the complete source layout. The requested local team-state helper is supported separately with its declared runtime dependencies.

Both `--format flat` (the default) and `--format deployed` consume the same resolved operation and section selection. A deployed snapshot retains all three complete registries under `.agents/registry/` and the selected rule bodies. Installed input uses that metadata to locate the retained bodies and refuses a whole-resource retrieval when required sections are absent.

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

The [configuration generator](config-templates/README.md#native-roles-and-model-selection) supplies the generic inherited roles, explicit Codex presets and Claude, OpenCode and Gemini adapters from the canonical role templates.

The shared source repositories store the canonical files. Deployments are generated at selected destinations. An explicitly selected research destination can install a generated `.agents` tree. The source policy uses `quality/policy_manifest.json`; the deployed policy uses its registered `.agents/quality/policy_manifest.json` with repository-root deployment paths. Discovery matches the actual policy module against the installed placement before treating the nested registry as a source root. Each layout registers its own resources and policy manifest; a changed resource invalidates the corresponding manifest. Deployment adoption preserves canonical root documents and records the exact adopted bytes through the deployed manifest and source snapshot.

## Distribution contract

For instruction maintenance, edit canonical owners and regenerate affected consumers once.

Consult this section for requested export, installation, synchronization or configuration work. The [operation registry](../../registry/operations.json) defines modes and conditional rule selection, the [resource registry](../../registry/resources.json) defines logical resource IDs and rule dependencies, and the [placement registry](../../registry/placements.json) defines physical locations and export aliases. Use the registered resource IDs and the selected layout when exporting or synchronizing; `python scripts/route_registry.py index --resource RESOURCE_ID` lists a resource's sections and prerequisites. Consult the relevant command section and its supported options. Compare common inputs once per batch boundary and recheck each destination immediately before writing.

For an operation export, select ECONOMIST (resource `core`), the final operation and its activated support/resources. Select the sections required by those operations. Short prose activates the bounded writing instructions. Check every active mandatory reference inside a standalone package. Request omitted optional capabilities as additional inputs when needed. Remote-repository fetches require explicit authorization. Locate resource paths through the declared placement and export aliases. Check required files, references, unique output names and requested size limits before producing the complete package in a new destination.

A plugin export (complete package layout in [Plugin publication](#plugin-publication)) uses `--format plugin`: native execution retains the runtime root, specialist resources remain in their own Skill, the knowledge collection is outside Skill directories, and project-work exposes common reference views plus one compressed cloud execution runtime. Entrances point directly to each owner's `instructions.md`; open known resources directly. Repository source retains its canonical layout. The economist's procedure owns consultation and bundle acquisition on a Skill-scoped host.

The configuration interface defaults to a diff, changes the explicitly selected clients or adopted project targets, and refuses unrecognized arguments or incompatible modes before writing. Load every selected destination and required input, then assemble all intended changes. An explicit devcontainer selection activates its update. Identify relative paths from the command's declared project root.

Dev-container startup runs `bash scripts/setup_ide_mcp.sh --write --client codex --codex-hooks` after dependency synchronization. This writes project `.codex/hooks.json` and `.agents/state/mcp-generated.json`, initializes `.codex/config.toml` at an empty destination and retains its existing settings. The generator loads that configuration to check the hook layer. Lifecycle execution writes session data under `.agents/state/codex-hooks`. Existing model/provider settings and unrelated hook entries retain their ownership. Native trust controls govern hook activation.

For each generated setting, compare the previous generated content, current content and proposed content. Update settings whose current values match their previous generated values. Preserve manual changes and mark the item manually owned. Recheck content immediately before applying and preserve detected concurrent changes. The helper uses per-file atomic replacement with optimistic rereads. Coordinate other writers across the interval between the final file inspection and replacement. For a caught multi-file write failure, roll back content whose current bytes still match this operation's writes. A process crash requires inspection of the actual destinations before resumption. Preserve entries identified by legacy name records until content ownership is established.

Use references to secrets in the existing environment or approved storage. Required configuration or installation failures must propagate as failures with the affected targets. Preserve successful work, diagnose failed items and retry the affected operation. Report the returned statuses; a successful operation result comes from the operation's response.


## Plugin publication

The plugin is built from tracked source by `scripts/export_project.py --format plugin`; Both hosts read `plugin.json` and `.codex-plugin/plugin.json`, both generated from `registry/plugin_identity.json`. Public manifests distribute the skills. Account-specific apps, MCP endpoints and credentials belong to the private distribution, outside the common resource registry. Plugin knowledge files live at root `knowledge/references` and in the execution bundle, outside Skill-local file inventories. Native lookup retains the same CLI; cloud lookup on an executor-free host uses the entrance's fixed source revision and the same prerequisite graph. For a Codex setup request, use the [Codex user configuration guide](config-templates/README.md#codex-user-configuration).

### Writing-record compatibility

Record format versions are independent of the plugin release version.
The paragraph schema defines the persisted writing contracts; a writing bundle
is a selected projection of a registered manuscript version; resumption starts
from a paragraph checkpoint. The reproduction inventory continues to describe the
files and their hashes in either kind of reproduction package.

| Record family | Version | Read and validate | Resume or transform |
| --- | --- | --- | --- |
| Paragraph checkpoint | 0 | `paragraph.py record check` validates the historical same-layout checkpoint with a migration warning. | Migrate into a new version-1 file before resuming or exporting. |
| Paragraph checkpoint | 1 | Read current and historical version-1 records that satisfy their existing contracts. | Resume under the existing state checks; regenerate selected unit and manuscript output with `record export`. |
| Writing bundle | 1 | `reproduction.py verify` checks the manifest, inventory, selected body and record. | Receive through `restore --root ROOT` into a separate working record. A paragraph checkpoint is the resume point. |
| Unrecognized or inconsistent format | Any | Refuse an unsupported version or report failed validation. | Keep the record's version and checksum as the tool wrote them. |

For a version change, record the changed fields, compatibility with old
readers and writers, necessary transformations and tests in this release
procedure. A backward-compatible feature addition uses a minor plugin
release; a correction that preserves the existing record contract uses a
patch release. A change to a persisted contract requiring readers to transform
old records uses a new record format version and a major plugin release.
Describe the supported migration direction and recovery instructions before
publishing an incompatible format. Retain the old reader or migration path
for the expressly supported versions.

On migration, retain the original file bytes, its SHA-256 and the embedded
manuscript versions. Run `record check` on the original, then
`record migrate --state OLD --output NEW` with a new output path. The
migration result binds the old and new files by `original_sha256` and
`output_sha256`; validate the new file and compare the preserved original
hash before using it. Repair a corrupt checkpoint by migration and keep its
saved checksum as written. See the
[paper workflow](../../skills/econ-writing/references/paper-workflow.md#regenerate-manuscript-and-record)
for the operation and the [paragraph schema](../../harness/paragraph.schema.json)
for the `WritingCheckpoint` (current schema), `WritingBundleRecord`,
`WritingBundleUnit` and `WritingBundleReceipt` definitions.

#### Writing-record format history

| Format | Change | Compatibility |
| --- | --- | --- |
| Paragraph 0 → 1 | Current checkpoint envelope and its explicit same-layout legacy conversion. | Migration to a distinct copy; original bytes and manuscript history remain intact. |
| Paragraph 1 (W1–W6) | Versioned requirements, designs, manuscript and unit history, editorial review and final check evidence; projected Markdown, Quarto, LaTeX and JSONL output. | Existing version-1 records remain valid when additions are absent and their applicable contracts hold. |
| Writing bundle 1 (W7) | Select a registered document revision, authorized paragraph projection and permitted evidence references and attachments; receive with distinct origin and reuse permissions. | New record family; the existing reproduction inventory stays as it is, and received text stays out of private author checkpoints. |

Before distribution, run the writing-record compatibility test in
`harness/tests/test_writing_record_compatibility.py` along with the existing
writing tests. It exercises the published workflow examples and the legacy
read and migration path. Build the plugin with the same canonical registry
and generated policy inventory used by those checks.

### Build a local package

1. Use the requested source commit and its registered source files. Edit `registry/plugin_identity.json` for the plugin name, version and description. From that Git repository run `python scripts/export_project.py --generate-entries` (it writes both manifests, the entries and the policy manifest), then `python scripts/export_project.py --check` (it builds the plugin into a temporary directory, so a distribution failure appears here), then `python scripts/export_project.py --format plugin --output /tmp/ers-release-new`. Omit `--output` to use a fresh directory under the system temporary directory. The policy ID and the identity version match, and every local reference in the packaged prose is registered.
2. Use the package, archive and extracted runtime paths in the exporter response. Record their hashes with the reported source commit and release version. Keep consulted originals, excerpts, reading logs and acquisition records in the private working record. Keep development environments, maintenance tools and local state in the source workspace. Preserve required notices and package requirements. The package and its record complete a local packaging request.

The native plugin exposes each Skill through its own `instructions.md` and common prose through `project-work/references/shared/`. Cloud execution uses `project-work/bundle`. Extract `references/runtime.zip` with `python -m zipfile -e references/runtime.zip RUNTIME` and execute from `RUNTIME`. The archive matches the native runtime and places its knowledge files in `knowledge/references`. On executor-free hosts, use the entrance's pinned domain index and semantic prerequisites at that revision. Authored knowledge changes trigger a rebuild.

`--format flat` and `--format deployed` select the requested operation and its activated rule bodies. Keep generated packages outside canonical Git tracking. After interruption, rerun generation from the same canonical source.

### Update an account release

Use the completed package and its recorded commit and hashes for an authorized account update. Obtain a missing package record through the local build procedure. Retrieve the target plugin's current release, manifests and App binding. Preserve the identity, complete prompts, presentation, ownership and connections as you apply the authorized changes. For a release version change, update `registry/plugin_identity.json` and the policy version together, then regenerate. Keep account-specific bindings in the private distribution.

Submit with the retrieved `expected_release_id` and explicit `delete_paths` for superseded files. Verify replacements and the execution archive before deleting replaced paths in a layout migration. Match the returned release, Skill entrances, resource owners, common views, binary runtime archive and full inventory to the candidate. Confirm authorized deletions and preserved connections.

### Reuse an exact release baseline

For an incremental account update, retain the complete candidate archive and file hashes from its immutable source commit. Match the target's current plugin and release IDs to a previously inspected and verified inventory and content baseline. Compare every candidate path and hash with that exact baseline. A transport archive carries all additions and modifications to files and manifests; explicit deletion paths identify retired files present in the current inventory. The account update overlays uploaded files and preserves omitted files under its declared interface. Submit with the matched `expected_release_id`; a release conflict requires retrieving and reconciling the changed source before retrying.

After saving, match the returned release and resulting inventory to the candidate and confirm every requested deletion. Verify the saved entry points, their affected rule or implementation bodies, and the provider-generated compatibility manifest. Reuse the exporter's completed reference and rule-body resolution for unchanged dependencies. Compare the effective App bindings and prompts with the retrieved baseline. Keep the candidate, baseline identity and actual update response in the existing publication record.

Open known common bodies directly through project-work. Consult a specialist body through its own package and known resource path. The runtime manifest identifies the native root and its identical archive. When a host appends a Skill file inventory to its main entry, count inventory tokens and authored-text tokens in their respective totals. Subsequent releases use the canonical source and the same account-metadata overlay.

### Data and authentication ownership

Public calculations load public sources or the current operator's explicitly configured credentials. EDINET and e-Stat use `EDINET_API_KEY` and `ESTAT_APP_ID`; absence is an error with registration instructions. The operator's key is required for credentialed requests. Save inputs, raw documents and valuation histories outside tracked source paths.

A private browser integration authenticates the caller before invoking MCP tools. API credentials, raw-object access, valuation lookup, parent references and history queries all use that authenticated identity. A global encryption key protects storage. API tools use caller-specific credentials. Configure encrypted credentials to both user and provider, and redact their values from status, URLs and logs. Keep the private app manifest, hosting configuration, service bindings and persistent data in the private distribution. Common-source synchronization preserves those private assets.

Public archives contain the canonical public source and selected generated dependencies. Private account updates retain the retrieved App bindings, prompts and configuration. Historical public commits and their source archives remain accessible after an ordinary cleanup commit; removing those objects requires a separately authorized history rewrite and, where applicable, host cache removal.

<a id="checked-artifacts-connection"></a>

### Checked Artifacts endpoint setup

Economics Checked Artifacts remains a separately selected integration. Its instruction package and the research plugin retain their existing identities. For Claude, supply the selected endpoint to the configuration generator:

```sh
ENABLE_ECONOMICS_CHECKED_MCP=1 \
ECONOMICS_CHECKED_MCP_URL='<your HTTPS MCP endpoint>' \
bash scripts/setup_ide_mcp.sh --write --client claude
```

For Codex, follow the [user configuration instructions](config-templates/README.md#codex-user-configuration). Keep personal endpoints and credentials in local configuration and credential storage. Preserve manually owned settings during regeneration. Authentication and research-data submission follow the user's authorization and the receiving service's controls. The selected certified workflow uses its existing policy, guidance, validation and publication operations.

## State migration

The user or runtime supplies explicit capacity, depth or attempt limits. Migration preserves saved outputs, bound check receipts, usage, holds and limit provenance. For a legacy task with missing declared deliverables, recover the request and register its requirements with set-contract. Previously completed tasks with a missing completion contract become blocked while their results remain saved. Migration assigns a legacy hold ID to permission/user-hold reasons with a missing identifier. Perform missing required operations against preserved current results; migration keeps calculations as saved.


An old evaluating state maps to running; interrupted maps to blocked with blocked_reason=interrupted. Schema-v4 migration preserves outputs, check receipts, authority, holds, attempt counts and usage. Where recorded consumed inputs identify exactly one parent output, migrate to that explicit consumes edge. Retain legacy dependency sets with several candidate parents intact as compatibility groups until the next relevant operation establishes the input contract. Migration keeps numerical results and completed stages.
