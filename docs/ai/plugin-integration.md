# Economics Research Skills integration

## Source and distribution

The Economics Research Skills source tree contains the shared instructions and implementation. Its canonical files are `runtime/`, `skills/`, `registry/`, `quality/`, `profiles/`, `harness/` and the registered maintenance scripts. `registry/resources.json` declares ownership and `registry/placements.json` declares repository and Project output paths. The exporter loads `plugin.json` and `.codex-plugin/plugin.json` as source manifests and checks their release versions during entry generation.

The exporter writes the generated inventory to `quality/policy_manifest.json` after writing the entries. Use its `--check` result to verify the versions and generated paths. It reports paths that require regeneration with exit code 1.

The synchronization command copies the common source to explicitly selected public or private destinations. Public manifests distribute the skills. Keep account-specific apps, MCP endpoints and credentials in the private distribution. A private distribution owns its account release, authenticated app bindings and service source; these are outside the common resource registry. Repository `.agents/` files, IDE entrances, Project exports and the plugin runtime use the same canonical instructions. Plugin knowledge files live at root `knowledge/references` and in the execution bundle, outside Skill-local file inventories. Native lookup retains the same CLI; cloud lookup on an executor-free host uses the entrance's fixed source revision and the same prerequisite graph. The synchronization receipt in `docs/ai/common-core.json` associates each synchronized destination with its source commit and managed file hashes.

For a Codex setup request, use the [Codex user configuration guide](config-templates/README.md#codex-user-configuration). For a repository sync, local package or account update, use the matching procedure below with the source and destination named in the request.

## Writing and execution

The resolver loads schema-3 operations/resources and schema-2 placements; it also loads existing schema-2 snapshots. the economist's procedure and the owning Skills govern inputs and completion. Every request for the current-stage bodies restores the kernel and its prerequisites; explicit complete-body reuse suppresses retained text. Whole-resource selections retain section dependency edges. Condition applicability and purpose metadata use the same resolver in readers, hooks and exporters. Bound method conditions outputs commands that retrieve knowledge bodies at contract. Bootstrap verification loads the resolver and catalogs. State, paragraph/argument execution and lexical checking enter through their resource dependencies. Modifications and external actions retain exact authority, output versions and actual responses. Resumption restores TEAM recovery rules.

`econ-writing` owns `compose`, `revise`, `explain`, `translate`, `convert`, `guidance` and explicitly requested `profile` work. Japanese clarity and concision requests reach `econ-writing` directly and use the [shared Japanese drafting and revision rules](../../runtime/WRITING.md). The historical `explain-before-shorten` selector resolves to `econ-writing:revise`; the independent skill is retired.

Follow [WRITING](../../runtime/WRITING.md) for writing from inspected sources and the [integration instructions](integration.md#supplied-document-defaults) to use the supplied templates.

[ECONOMIST](../../runtime/ECONOMIST.md) owns entry, authority and completion; [WRITING](../../runtime/WRITING.md) owns expression, and specialist Skills own their procedures. [TEAM](../../runtime/TEAM.md#review-findings-and-independence) owns explicitly selected independent review. The [state interface](../../harness/state.md) retains source bindings and paragraph/argument state when the selected workflow needs them. The separately selected Checked Artifacts service owns its validation and publication operations.

## Synchronize repositories

Use [the integration commands](integration.md#common-core) to compare the selected source and destinations, inspect ownership conflicts and pin current HEADs. Synchronize committed source or match a completed working source to the comparison's `common_content_id` with `--expect-source-content`. Synchronize the registered canonical source. Retire development artifacts and tracked generated deployments through explicit deletions; preserve project-owned research data and local state. Transfer retired paths with `--move` or `--delete`, retain project-owned paths, and stage the explicit changed files. Before committing or pushing, inspect the exact candidate tree and its tracked generated files. Distribute canonical rules, technical examples, code, templates and public citations; keep consulted originals, excerpts, reading logs and acquisition records in the private working record outside both repositories. Regenerate each destination’s policy manifest from its adopted canonical files.

Consult each destination's project instructions before syncing. Preserve its installed-plugin setup, project specification, research code, data, results and site. Mini owns its lightweight template. Full owns its dependencies, Pixi and rv locks, and environment configuration.

## Publish the plugin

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
| Unrecognized or inconsistent format | Any | Reject an unsupported version or report failed validation. | Keep the record's version and checksum as the tool wrote them. |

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

1. Use the requested source commit and its registered source files. From that Git repository run `python scripts/export_project.py --generate-entries`, then `python scripts/export_project.py --check`, then `python scripts/export_project.py --format plugin --output /tmp/ers-release-new`. Omit `--output` to use a fresh directory under the system temporary directory.
2. Use the package, archive and extracted runtime paths in the exporter response. Record their hashes with the reported source commit and release version. Keep consulted originals, excerpts, reading logs and acquisition records in the private working record. Keep development environments, maintenance tools and local state in the source workspace. Preserve required notices and package requirements. The package and its record complete a local packaging request.

The native plugin exposes each Skill through its own `instructions.md` and common prose through `project-work/references/shared/`. Cloud execution uses `project-work/bundle`. Extract `references/runtime.zip` with `python -m zipfile -e references/runtime.zip RUNTIME` and execute from `RUNTIME`. The archive matches the native runtime and places its knowledge files in `knowledge/references`. On executor-free hosts, use the entrance's pinned domain index and semantic prerequisites at that revision. Authored knowledge changes trigger a rebuild.

`--format flat` and `--format deployed` select the requested operation and its activated rule bodies. Keep generated packages outside canonical Git tracking. After interruption, rerun generation from the same canonical source.

### Update an account release

Use the completed package and its recorded commit and hashes for an authorized account update. Obtain a missing package record through the local build procedure. Retrieve the target plugin's current release, manifests and App binding. Preserve the identity, complete prompts, presentation, ownership and connections as you apply the authorized changes. For a release version change, update the public plugin manifests and policy version together. Keep account-specific bindings in the private distribution.

Submit with the retrieved `expected_release_id` and explicit `delete_paths` for superseded files. Verify replacements and the execution archive before deleting replaced paths in a layout migration. Match the returned release, Skill entrances, resource owners, common views, binary runtime archive and full inventory to the candidate. Confirm authorized deletions and preserved connections.

### Reuse an exact release baseline

For an incremental account update, retain the complete candidate archive and file hashes from its immutable source commit. Match the target's current plugin and release IDs to a previously inspected and verified inventory and content baseline. Compare every candidate path and hash with that exact baseline. A transport archive carries all additions and modifications to files and manifests; explicit deletion paths identify retired files present in the current inventory. The account update overlays uploaded files and preserves omitted files under its declared interface. Submit with the matched `expected_release_id`; a release conflict requires retrieving and reconciling the changed source before retrying.

After saving, match the returned release and resulting inventory to the candidate and confirm every requested deletion. Verify the saved entry points, their affected rule or implementation bodies, and the provider-generated compatibility manifest. Reuse the exporter's completed reference and rule-body resolution for unchanged dependencies. Compare the effective App bindings and prompts with the retrieved baseline. Keep the candidate, baseline identity and actual update response in the existing publication record.

Open known common bodies directly through project-work. Consult a specialist body through its own package and known resource path. The runtime manifest identifies the native root and its identical archive. When a host appends a Skill file inventory to its main entry, count inventory tokens and authored-text tokens in their respective totals. Subsequent releases use the canonical source and the same account-metadata overlay.

## Data and authentication ownership

Public calculations load public sources or the current operator's explicitly configured credentials. EDINET and e-Stat use `EDINET_API_KEY` and `ESTAT_APP_ID`; absence is an error with registration instructions. The operator's key is required for credentialed requests. Save inputs, raw documents and valuation histories outside tracked source paths.

A private browser integration authenticates the caller before invoking MCP tools. API credentials, raw-object access, valuation lookup, parent references and history queries all use that authenticated identity. A global encryption key protects storage. API tools use caller-specific credentials. Configure encrypted credentials to both user and provider, and redact their values from status, URLs and logs. Keep the private app manifest, hosting configuration, service bindings and persistent data in the private distribution. Common-source synchronization preserves those private assets.

Public archives contain the canonical public source and selected generated dependencies. Private account updates retain the retrieved App bindings, prompts and configuration. Historical public commits and their source archives remain accessible after an ordinary cleanup commit; removing those objects requires a separately authorized history rewrite and, where applicable, host cache removal.

<a id="checked-artifacts-connection"></a>

## Checked Artifacts endpoint setup

Economics Checked Artifacts remains a separately selected integration. Its instruction package and the research plugin retain their existing identities. For Claude, supply the selected endpoint to the configuration generator:

```sh
ENABLE_ECONOMICS_CHECKED_MCP=1 \
ECONOMICS_CHECKED_MCP_URL='<your HTTPS MCP endpoint>' \
bash scripts/setup_ide_mcp.sh --write --client claude
```

For Codex, follow the [user configuration instructions](config-templates/README.md#codex-user-configuration). Keep personal endpoints and credentials in local configuration and credential storage. Preserve manually owned settings during regeneration. Authentication and research-data submission follow the user's authorization and the receiving service's controls. The selected certified workflow uses its existing policy, guidance, validation and publication operations.
