---
phase: quick-261206-hbz
plan: "261206-hbz"
type: execute
wave: 1
depends_on: []
autonomous: true
requirements: [ISO-01, ISO-03, MIG-03, MIG-04, MIG-05, OPS-02, OPS-03, OPS-05, CUR-06, CUR-07]
files_modified:
  - scripts/solidstats_memory_governance.py
  - scripts/render-memory-manifests.py
  - k8s/memory/20-mempalace.yaml
  - tests/test-solidstats-memory-governance.py
  - scripts/configure-solidstats-memory-client.py
  - scripts/probe-solidstats-memory.py
  - k8s/memory/40-backup.yaml
  - scripts/solidstats_memory_backup_oracle.py
  - scripts/validate-memory-manifests.py
  - tests/test-memory-runtime-contract.py
  - tests/test-memory-cutover-contract.py
  - docs/solidstats-memory.md
estimate:
  tokens: 45000
  raw_tokens: 45000
  tasks: 3
  confidence: low
must_haves:
  truths:
    - Existing SolidStats interactive bearer and registration support bounded project reads and guarded active writes through the actual server.
    - Content edits use exact logical ID and revision. Stale or concurrent requests cannot erase other edits or change placement, classification, or archive records.
    - The owning active drawer carries each explanation. Exact logical-ID navigation shows current incoming and outgoing links, including verified same-owner archive targets.
    - A separate operator route alone can perform exact approved active relocation, invalidation, and deletion. Interactive clients and the backup verifier cannot invoke it.
    - Interruption, restart, and paired backup restoration preserve or recover consistent drawer/index state before activation.
  artifacts:
    - path: scripts/solidstats_memory_governance.py
      provides: Pinned server startup delegate, scoped interactive operations, private operator and backup boundaries, native graph projection
    - path: tests/test-solidstats-memory-governance.py
      provides: Isolated backend, transport, concurrency, and interruption acceptance
    - path: k8s/memory/20-mempalace.yaml
      provides: Single scoped SolidStats writer with matching generated integrity pin
    - path: k8s/memory/40-backup.yaml
      provides: Verified package and scoped post-restore behavior oracle
  key_links:
    - from: k8s/memory/20-mempalace.yaml
      to: scripts/solidstats_memory_governance.py
      via: Rendered read-only launch module and expected source digest
    - from: scripts/configure-solidstats-memory-client.py
      to: scripts/solidstats_memory_governance.py
      via: Exact server tool names bound atomically to the existing registration
    - from: k8s/memory/40-backup.yaml
      to: scripts/solidstats_memory_governance.py
      via: Private writer-recovery-only operation and frozen native graph metadata
---

<!-- The GSD plan format requires XML tags around its Markdown sections. -->
<!-- markdownlint-disable MD013 MD033 MD041 -->

<objective>
Provide the deployed SolidStats service with enforceable project-memory governance and exact two-way drawer navigation. Produce an isolated acceptance result for the real pinned service, a rollback-ready runtime change, and a handoff for the coordinator's publication sequence.
</objective>

<context>
Base: infrastructure, gsd/v4.0-solidstats-memory-isolation, c5bda3976164183b7018022b1353f089f5db3038. The mounted consumer bundle remains authoritative until the coordinator publishes and synchronizes the reviewed canonical successor in solid-stats/agent-instructions. Old CUR-06 records acceptance of a historical client filter. This task supersedes its tool-set shape and preserves its least-privilege intent without rewriting historical receipts or phase status.

@AGENTS.md
@.agent-instructions/solidstats/AGENTS.md
@.agent-instructions/solidstats/MEMORY.md
@.agent-instructions/solidstats/GSD.md
@.planning/PROJECT.md
@.planning/REQUIREMENTS.md
@.planning/ROADMAP.md
@.planning/STATE.md
@docs/solidstats-memory.md
@docs/unified-memory.md

The parent coordinator owns any live access, operator acceptance, generated consumer sync, GSD closeout, and publication. Isolated execution uses synthetic content, tokens, local disposable collections and metadata directories, plus verified pinned artifacts. The project graph's community summary predates this subsystem [src: .planning/graphs/GRAPH_COMMUNITIES.md]; use the checked-in consumers in the premises below for blast radius and refresh the project graph after implementation through the owning workflow. This is separate from the project memory drawer index.
</context>

<premises>
| Claim | Source | Check |
| --- | --- | --- |
| The SolidStats writer uses native HTTP MCP at port 8765 and metadata under /data/palace. | [src: k8s/memory/20-mempalace.yaml#L136] | `rg -n 'mempalace-mcp|/data/palace|MEMPALACE_MCP_HTTP_TOKEN' k8s/memory/20-mempalace.yaml` |
| The current client policy and smoke suite contain legacy native mutation assumptions. | [src: scripts/configure-solidstats-memory-client.py#L28] [src: scripts/probe-solidstats-memory.py#L861] | `rg -n 'PHASE21_TOOLS|CURATOR_CLIENT_TOOLS|probe_curator_uat' scripts/configure-solidstats-memory-client.py scripts/probe-solidstats-memory.py` |
| Recurring SolidStats completion depends on restored writer behavior, and its Job currently uses interactive add/delete and a legacy destination. | [src: k8s/memory/40-backup.yaml#L634] [src: scripts/operate-shared-memory.py#L230] | `rg -n 'phase21-backup-oracle|mempalace_delete_drawer|behavior-oracle=pass' k8s/memory/40-backup.yaml scripts/operate-shared-memory.py` |
| Qdrant's active physical collection, private credentials, package parity and shared host lock are operational invariants. | [src: docs/unified-memory.md#active-recurring-backup-binding] | `rg -n 'physical collection|shared operation lock|fingerprint' docs/unified-memory.md` |
| Native tool dispatch and graph integration must be checked against the exact runtime artifact. The coordinator observed v3.11.0 Ready and unscoped tools/list. The proposed seam is TOOLS in the pinned official protocol. | [Upstream v3.11.0 protocol](https://github.com/MemPalace/mempalace/blob/v3.11.0/mempalace/mcp_server/protocol.py) | Task 1 isolated image gate checks actual OCI identity, import/schema/dispatch, transport, native graph path and exact DB columns/indexes before accepting the seam. A name match alone is insufficient. |
</premises>

<assumption_delta_decision>
no-change. Keep the existing logical drawer ID, SolidStats MCP identity and storage ownership. A revision qualifies a write to that same identity. The separate operator credential grants a different operation on that same record.
</assumption_delta_decision>

<tasks>

<task type="tracer" tdd="true">
<name>1. Enforce one active drawer edit through the pinned writer</name>
<files>scripts/solidstats_memory_governance.py, scripts/render-memory-manifests.py, k8s/memory/20-mempalace.yaml, scripts/validate-memory-manifests.py, tests/test-solidstats-memory-governance.py</files>
<behavior>
Real isolated transport initially fails the expected exact allowlist and content CAS checks. Valid active edit preserves identity, wing, room, classification, provenance and other existing metadata. Two clients holding one revision yield one success and one conflict. An archive or wrong destination is rejected with byte-for-byte unchanged records. Direct client calls absent from the exposed registry are rejected by the server.
</behavior>
<action>
Inspect the approved 3.11.0 artifact and its packaged Python entrypoint, HTTP route/auth/dispatch, exact drawer reads and content writes, and native graph module. Compare with pinned official source. Confirm the graph path belongs to the backed-up palace metadata subtree. Bind a small in-process startup delegate to the native registry before any listener starts, with explicit version, expected imports, schema and handler checks. Abort on mismatch. Keep current pinned image, model cache, ports, network policy, alias and storage. Use the existing renderer for a digest-verified read-only module mount scoped to the SolidStats writer [src: scripts/render-memory-manifests.py#L27] [src: k8s/memory/20-mempalace.yaml#L136]. Make the existing manifest validator enforce the scoped entrypoint and digest binding. Confirm the live overlay's inputs from coordinator evidence before considering any rollout. Preserve native initialize, protocol negotiation, health, streaming/session behavior and benign read result shapes.

Use an explicit interactive registry. Preserve mempalace_list_rooms, mempalace_search, mempalace_list_drawers, mempalace_get_drawer and mempalace_check_duplicate names and supported caller arguments, with bounded query/limit/pagination and no alternate collection selectors. Preserve mempalace_add_drawer with checked content and exact canonical active wing/room. Read exact returns the current opaque revision as an additive field and distinguishes absence from backend failure. Add solidstats_edit_drawer_content with drawer_id, expected_revision and content. Reject unexpected args, archive or unresolved/invalidated records, noncanonical write selectors, and protected metadata changes. Reserve the existing provenance/identity structure. Keep source-backed review and additional provenance in the owner workflow. Use validated old content and preserved non-content data, check persisted exact scope and new generation, and include stable typed errors for invalid input, wrong destination, missing record, revision conflict and indeterminate outcome.

Serialize read/compare/write/readback and duplicate-check/insert in the one writer process across interactive and later private operations. Prove single-instance fencing with the existing Recreate and shared backup freeze paths. An opaque generation must survive restart and distinguish A→B→A. Handle legacy drawers without a bulk rewrite, including compound/chunked records if the pinned backend returns them. Reject an unprovable metadata-preserving mutation before writing. Assert a verified alias match for historical read/dedup only, never silently relocate or create with an alias. Scope normal adds to frontend, backend, fetcher, devops and common and the six active rooms of the managed memory contract. Install no new packages. Add source and runtime test modes to the same test entrypoint. Runtime mode requires explicit local verified MemPalace and Qdrant fixtures and errors if unavailable.
</action>
<verify>
<automated>python3 -B tests/test-solidstats-memory-governance.py --isolated</automated>
<fails_when>The command exits nonzero or the pinned isolated MCP transport fails to verify exact active readback, preserved metadata, stale and competing revision rejection, duplicate prevention, or denial of forbidden calls and destinations.</fails_when>
</verify>
<done>The actual scoped writer returns an exact edited active drawer through its public server transport on synthetic data. Missing/invalid token, wrong destination, native update/delete, stale revision, same-revision race and duplicate add tests pass. Existing read schemas and health pass. No fallback to a broader registry starts on mismatch.</done>
</task>

<task type="auto" tdd="true">
<name>2. Add exact drawer navigation and curator-only changes</name>
<files>scripts/solidstats_memory_governance.py, scripts/configure-solidstats-memory-client.py, scripts/probe-solidstats-memory.py, tests/test-memory-cutover-contract.py, tests/test-solidstats-memory-governance.py</files>
<behavior>
Exact lookup follows both directions and keeps multiple same-room links distinct. Duplicate add/retirement is idempotent and active-to-archive links preserve archive bytes. Invalid owner, invalid predicate, stale revision, forged plan and ambiguous endpoints produce no out-of-scope mutation. Each simulated interrupted stage recovers or reports a precise incomplete operation without reporting a stale edge as valid.
</behavior>
<action>
Add solidstats_get_drawer_links with drawer_id and bounded pagination, and solidstats_change_drawer_link with source_drawer_id, expected_revision, relation_type, target_drawer_id, action add or retire, and explanation on add. Resolve both exact logical IDs against authoritative data. Apply a bounded lowercase relation-type grammar and reject non-project namespaces, malformed fields, self-links, ambiguous aliases, archive sources and invalidated endpoints. The active source's Related drawers section uses one line per relation in the form "- type | solidstats_memory:target-logical-id | explanation". Preserve unrelated content and use a strict parser. A valid same-owner archive target requires the agreed owner/provenance mapping and current verification evidence. Validate supplied evidence and owner structurally; the coordinator is responsible for primary-source verification. For a shared role wing, a wing match alone cannot establish repository ownership. Do not copy relation commentary to the archive or SQLite. Route edits that affect relation lines through the same validated diff/concurrency/recovery logic so indirect text edits cannot bypass endpoint validation.

Use the native SQLite graph with exact drawer:solidstats_memory:&lt;logical-id&gt; nodes and drawer_link_&lt;type&gt; predicates. Confirm indexed queries on both sides, bound result size, parameterize inputs and deduplicate by exact ordered tuple. Use native active/retired semantics where suitable and define exact re-add behavior. Check the active owning line and both current endpoints before exposing an indexed edge. Detect an outgoing line without a projected edge and surface incompleteness rather than silently presenting a healthy empty result. Record recoverable per-operation intent within the existing metadata boundary before changing the drawer, with minimal revision/tuple state and no duplicate explanations. After exact drawer readback, reconcile the derived index from authoritative text and mark completion. Re-read and reconcile outstanding work under the lock after interruption, on retry and before claiming readiness/consistent backup. Never infer retirement from a read failure. Verify fault injection before and after drawer/index writes and restart, including interrupted incoming-link retirement for curator operations.

Expose private curator apply through a pod-local Unix socket owned by the writer UID, mode 0600, in its writable runtime directory. Use the existing restricted operator exec route to submit the exact approved request through that socket in the same writer process. Verify it is absent from nginx/public Services and MCP tools. Require exact approved batch input with a digest binding the canonical normalized actions, logical IDs, expected revisions, destinations, reasons and affected relation owners/tuples. Bind approval to the existing external operator authority and do not accept interactive self-assertion as approval. Prevalidate every entry including incoming/outgoing retirement and the immutable archive boundary before the first write. Scope operations to exact active relocation, whole-record invalidation and deletion. Preserve identity/valid provenance and record attempts/outcomes without content or credentials. Verify the approved effect, link retirement and exact readback. Enforce stale/replay handling and recovery of only unfinished authorized actions with no new authority inferred. Do not index separate general graph facts or expose native graph, diary, tunnel, mining or raw write APIs [src: .agent-instructions/solidstats/MEMORY.md#frozen-archive-wings].

Add an atomic successor client policy for exactly the runtime interactive registry. Preserve accepted historical rollback/prestate classification and unrelated registration bytes [src: scripts/configure-solidstats-memory-client.py#L443]. Split existing probes into historical modes and current scoped acceptance. Preserve initialization, authenticated/unauthenticated health and private boundary checks. Require direct server tools/list set equality and per-tool denial against the unfenced names in historical probes, in addition to the fresh Codex session's filtered tool list. Verify invocation permissions with negative and positive argument/credential combinations. Leave historical Phase 21 restore and reports meaningful without treating them as current acceptance.

Add a dedicated authenticated POST /internal/backup-writer-check route for the recurring Job's value-free post-restore behavior check. Use a distinct backup-only credential and validate the existing Service/NetworkPolicy route and exact public nginx location. The check cannot accept an ID, drawer body, scope, arbitrary method or protected credential. Limit reachability to the Job path and reject outside callers even at the underlying listener. Generate a unique devops/uat-&lt;nonce&gt; drawer server-side, verify exact create/read/scope/delete/absence under the same writer lock, and retain only enough durable scoped state for exact cleanup on restart. Test route/role rejection and interruption/cleanup in isolated acceptance. The Job adopts this route in Task 3.
</action>
<verify>
<automated>python3 -B tests/test-solidstats-memory-governance.py --isolated</automated>
<fails_when>The command exits nonzero or the pinned isolated runtime fails to verify exact links in both directions, idempotent retirement, interrupted-write reconciliation, archive immutability, or role denial on the curator and backup paths.</fails_when>
</verify>
<done>Real pinned runtime demonstrates the exact graph queries, native index persistence, compare-and-set conflict, link repair and isolated operator path. Native tools, interactive credential and request selectors cannot bypass curator restrictions or mutate archived records.</done>
</task>

<task type="auto">
<name>3. Preserve client and backup verification and prepare gated rollout</name>
<files>k8s/memory/40-backup.yaml, scripts/solidstats_memory_backup_oracle.py, tests/test-memory-runtime-contract.py, docs/solidstats-memory.md</files>
<action>
Preserve recurring backup safety, owner reference, shared lock, suspended templates and both final markers [src: k8s/memory/40-backup.yaml#L634] [src: scripts/operate-shared-memory.py#L230]. Replace the verifier's legacy interactive delete with a separately authenticated service-internal recovery check for its own server-generated devops/uat-&lt;nonce&gt; fixture. Reuse an existing appropriate secret binding if proven distinct from interactive/curator credentials, otherwise provision a dedicated backup-probe secret via the coordinator and test manifests with dummy references. Keep exact create/read/scope/delete/absence evidence and fail the Job when any stage is incomplete. Reconcile this test fixture exactly if interrupted. Prove the paired export occurs with the writer fenced and native SQLite journal/WAL accounted for. Restore the unchanged package format to isolated paths and a new isolated physical collection without publishing an alias. Verify active drawer parity, archive immutability, SQLite integrity and both indexed directions after restore/restart, plus a failed attempt against a wrong destination before import. Keep historical backup result validation separate from the new check. Update runtime contract tests; preserve current workload/backup wiring outside this boundary.

Document the exact wire contract, operator procedure and artifact/digest bindings in the existing runbook. Before rollout, require isolated actual pinned MemPalace plus Qdrant acceptance at the correct route, valid paired restore, fixture cleanup, independent GSD code/security review and full affected-policy review. ASVS Level 2 mitigates medium and higher and blocks rollout on open high or critical findings. Pass reviewed current code and manifest identities, command/evidence output, old/new rollout ordering and rollback steps to the main coordinator. The coordinator alone quiesces writes, verifies fresh recovery and the actual overlay, stages compatible service and backup/coordinator templates under the shared lock, verifies the live scoped path and a full recurring backup cycle, then updates clients in fresh sessions and publishes/syncs the canonical governance contract. Prevent mixed-version writes during transition. A failed gate holds activation. Roll back within the reviewed boundary using the previous immutable bundle with writes fenced, or recover in place after scoped writes, preserving new valid data and archived content.
</action>
<verify>
<automated>
python3 -B tests/test-solidstats-memory-governance.py --isolated
python3 -B tests/test-memory-runtime-contract.py
python3 -B tests/test-memory-cutover-contract.py
python3 -B tests/test-unified-memory.py
python3 -B tests/test-shared-memory-coordinator.py
python3 -B scripts/validate-memory-manifests.py --allow-operator-placeholders
python3 -B scripts/validate-memory-nginx.py --allow-operator-placeholders
</automated>
<fails_when>Any command exits nonzero or the checks fail to establish scoped client and manifest policy, successful writer recovery with exact fixture cleanup, both link directions after paired isolated restore, and rejection of the wrong restore destination.</fails_when>
</verify>
<done>Source tests and isolated real-runtime tests pass with exact fixture cleanup. Restored synthetic package proves both directions and correct writer recovery. The runbook and parent handoff have enough exact inputs to execute or recover the rollout and distinguish pending live checks from observed acceptance.</done>
</task>

</tasks>

<threat_model>

| ID | STRIDE and boundary | Severity | Disposition | Mitigation and verification |
| --- | --- | --- | --- | --- |
| T-261206-hbz-01 | Spoofing, public MCP and internal operator/backup role | High | mitigate | Independent credentials and non-public curator listener. Test missing, invalid, interactive, backup and curator credentials on all routes. |
| T-261206-hbz-02 | Elevation, native registry and deployment overlays | High | mitigate | Allowlist list and call before bind, pin startup identity, preserve native transport. Direct calls and unexpected aliases fail even without the Codex filter. Verify actual rendered overlay and single server on pinned image. |
| T-261206-hbz-03 | Tampering, interactive requests to active/archive storage | High | mitigate | Strict schemas, exact IDs, authoritative owner checks and metadata preservation. Test wrong wing/room/owner, protected fields, archive paths and cross-store target rejection. |
| T-261206-hbz-04 | Tampering, same-drawer concurrency and split storage | High | mitigate | Shared writer lock, durable generation and graph reconciliation. Test stale/ABA, competing writers, crash/restart and repeated calls. |
| T-261206-hbz-05 | Repudiation, operator approval boundary | High | mitigate | Bind exact approved batch to digest, protected operator route and value-free recorded outcomes. Test changed scope, stale revision, replay and partial recovery. Shared interactive bearer identifies a service role only. |
| T-261206-hbz-06 | Information disclosure, project search, graph and logging | High | mitigate | Exact qualified identities, strict data/predicate boundaries, bounded project reads and sanitized diagnostics. Test denied cross-store endpoints and absence of tokens/content in evidence and errors. |
| T-261206-hbz-07 | Denial of service, discovery and request processing | Medium | mitigate | Bound request bytes, lists and graph pagination, use indexed lookup and finite operation deadlines. Test excessive inputs and both query plans, including healthy empty versus unavailable. |
| T-261206-hbz-08 | Tampering and loss, backup to restored writer | High | mitigate | Active alias, frozen consistency boundary, checksummed paired package and isolated restore. Verify wrong target rejected, native graph integrity, parity, writer behavior and upcoming backup template hash. |
| T-261206-hbz-09 | Elevation, recurring backup probe | High | mitigate | Narrow dedicated operation and identity, no caller-selected fixture or general mutation. Check role isolation, exact cleanup and interruption recovery. |
| T-261206-hbz-SC | Tampering, dependencies and generated mounts | High | mitigate | Preserve existing immutable runtime, no package installs, digest-check source mount and verify exact rendered manifests. |

</threat_model>

<source_audit>

| Source | Covered outcome |
| --- | --- |
| ROADMAP / PROJECT v4.0 goal | Separate project identity and storage boundary, scoped authoritative writes, isolated recovery and rollout in Tasks 1–3. |
| REQUIREMENTS | ISO-01/03, MIG-03/04/05, OPS-02/03/05 and CUR-06/07 are affected compatibility obligations. Remaining migration and Phase 22 archive distillation stay under their existing phases. |
| Research inputs | Pinned runtime dispatch, current client policy, metadata backup and shared lock in the premises ledger. Prove unresolved package seams on the exact artifact before implementing dependent operations. |
| Approved decisions and reviewed canonical successor | Same-owner historical links, typed bidirectional navigation, content-only CAS, separate operator changes, archive immutability, reconciliation and rollout after isolated acceptance are Tasks 1–3. Runtime repository implements scoped primitives. Canonical contract and GSD workflow ownership stay in their source repository with the parent coordinator. |
| API coverage and schema hook | Existing owned MCP transport reused. Public supported capabilities are exhaustively named in Tasks 1–2. Native legacy writes and generic graph/diary/tunnel/mining are intentional exclusions per scope. The native SQLite index is a locally verified projection, with no external API or ORM schema push. |

</source_audit>

<verification>
Record baseline and exact candidate digests, observed test results and counts, denial coverage, runtime/version and fixture identities, exact cleanup, backup/restore result, and review disposition. Source-only runs, simulated faults, real isolated transport runs and parent-observed live results carry distinct evidence.
</verification>

<success_criteria>
Both ordinary and operator users can perform only their authorized SolidStats operations through the same writer, with archive records immutable and exact verified drawer links reachable from either endpoint. Isolated persistence, reconciliation, backup restore and review support a coordinated rollout, with any live status supported by separate observed evidence.
</success_criteria>

<output>
Coordinator writes .planning/quick/261206-hbz-solidstats-memory-governance-and-drawer-/261206-hbz-SUMMARY.md after execution and verification.
</output>
