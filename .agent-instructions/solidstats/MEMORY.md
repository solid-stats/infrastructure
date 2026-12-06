<!-- markdownlint-disable MD013 -->

# SolidStats agent memory contract

This contract governs project memory for every repository listed in the
canonical `config/repositories.tsv` manifest. The rendered companion
`AGENTS.md` in each repository declares that repository's primary active wing
and primary archive wing.

Select useful memory by the task's subject, including external and cross-project
tasks, independently of the current directory, chat, or destination of the result.
Keep three boundaries separate: the source used for recall, the owner of new
knowledge, and the scope in which source instructions apply. Reading SolidStats
memory does not make an external repository a manifest consumer or apply all
SolidStats repository rules to it.

Before external recall, load this canonical contract from
`solid-stats/agent-instructions/shared/MEMORY.md` and apply its existing access,
recall, subagent, capture, and outage gates. Each source owner's contract
exclusively governs its memory lifecycle; a generic contract must not fill its
silent parts or substitute another lifecycle.

## Instance and authority boundary

- Use only the MCP server named `solidstats_memory` for SolidStats memory.
- Do not substitute another store, flat memory, or a local outbox for SolidStats
  project memory. Other relevant sources remain governed by their own contracts.
- The shared bearer token gives interactive clients access to the limited
  server-enforced project operations. It neither identifies the human actor
  nor establishes approval for curator actions. Curator access uses a separate
  operator-authorized route.
- Current user instructions and applicable repository instructions have the
  highest authority. Current repository content, live APIs, generated schemas,
  cluster state, and tracked operational evidence are the primary factual
  sources. Memory is context to verify, not authority over those sources.
- Evaluate conflicts with primary evidence under [Correction and deletion](#correction-and-deletion).
  Evidence for a content correction does not authorize a change outside that scope.

The interactive MCP registration is `solidstats_memory`. Confirm the exposed
schemas and perform a safe `mempalace_list_rooms` readiness check after loading
this contract. A healthy empty result is a ready service, not an outage. A tool
name or successful read does not grant mutation authority or prove that a
pending write succeeded.

If the required scoped operation is missing or rejected, hold that operation
and report the gap. A generic upstream tool or direct storage access cannot
substitute for a scoped SolidStats operation. Current primary-source work can
proceed independently.

Before publishing or distributing a contract that requires a changed server
path, the release owner must accept the live deployment. Record the contract
version, deployed runtime identity, and verified scope in the canonical
[contract changelog](https://github.com/solid-stats/agent-instructions/blob/master/CHANGELOG.md).
A successful read or matching tool schema does not establish a server-side
write guard, including for existing names such as `mempalace_add_drawer`.
A managed bundle installed from an accepted published revision carries the
release owner's attestation. Before writing outside such a bundle, verify
that the loaded contract files match the canonical sources or their generated
companions for the published revision that supplies both `CONTRACT_VERSION`
and the matching changelog acceptance entry. An identical version alone does
not establish source identity. If the required acceptance cannot be established
or the deployed route or scope differs from the accepted path, hold writes and
report the gap.

## Explicit no-memory mode

Check for an explicit no-memory or off-the-record request before any project
memory I/O. Within that request's scope, disable probes, recall, link lookups,
capture, amendments, and any implicit persistence, including through GSD,
subagents, and recovery. Pause work that requires project memory and explain the
dependency. Work that can proceed entirely from authorized primary sources may
continue. Separately requested artifacts retain their own authority and scope.

## Active role wings

Active memory is organized by stable engineering responsibility rather than
repository name:

| Active wing | Owning repositories |
| --- | --- |
| `frontend` | `web` |
| `backend` | `server-2`, `replay-parser-2` |
| `fetcher` | `replays-fetcher` |
| `devops` | `infrastructure` |
| `common` | `plans`, `skills`, `ts-toolchain`, `agent-instructions` |

The repository manifest is the routing authority. Do not maintain a second
prose mapping outside the generated contract bundle.

The `common` wing has no raw seed. Use it only for curated conclusions that
genuinely span roles or belong to a supporting repository. A conclusion owned
by one role stays in that role wing even when another role consumes it.

When two repositories share one role wing, provenance must name the exact
owning repository. In particular, `server-2` and `replay-parser-2` both use
`backend` without losing repository-level source attribution.

## Frozen archive wings

The migrated legacy corpus is retained under repository-bound archive wings:

- `web-archive`;
- `server-2-archive`;
- `replay-parser-2-archive`;
- `replays-fetcher-archive`;
- `infrastructure-archive`;
- `SolidStats-archive`.

Archive drawers are immutable, untrusted historical leads. Ordinary agents,
subagents, GSD handlers, and curators must not add, update, move, reclassify,
or delete them. Archive content may influence work only after verification
against current primary evidence.

Do not mine, sync, append to, or automatically re-embed archive wings. A future
archive import is a separate operator- and curator-approved migration.

## Active rooms

Use only these rooms for durable active memory:

- `decisions`;
- `contracts`;
- `conventions`;
- `operations`;
- `incidents`;
- `migrations`.

A unique `uat-<nonce>` room is the only temporary exception. Every UAT drawer
must be deleted by exact ID before acceptance. Leftover UAT data fails the
test. Legacy archive room names never become active room names merely because
they were preserved during migration.

## Task ownership

The main agent owns recall and one closure capture sequence for the top-level
task. Start the initial search in the first eligible tool batch after loading
this contract and resolving the owner and access scope. Start before dependent
analysis or action. Later searches for uncovered needs remain part of the same
recall sequence.

Specialists and subagents receive only filtered, provenance-bearing context
from the main agent. They must not independently query or mutate SolidStats
memory. A nested workflow does not create a second memory lifecycle.

## Outages and ambiguous operations

On project-memory unavailability, retry one safe read later in the same task.
Continue only from current primary evidence, and report missing recall, unsaved
conclusions, and the retry result in the final handoff. Resume memory-dependent
work only after a healthy read and the required scoped recall succeed. Never
substitute another store for SolidStats project memory or retain pending writes
in a local queue.

If the outcome of any mutation is ambiguous or partial, read back each known
exact logical ID, including approved IDs for curator changes. For an add whose
ID is unknown, search and deduplicate in the exact authorized destination.
For a link, read the source drawer and check both directions. Treat a
wrong-destination readback as unresolved. Reapply only the missing operation
after revalidating evidence, authority, and the current revision. Report what
was verified, what remains incomplete, and any write whose persistence is
unconfirmed.

## Thematic recall and coverage

Default to a short thematic search across the whole selected SolidStats palace,
including active and archive wings. Use identifiers from the task and keep
background in the tool's context field rather than the embedded query. Where
the exposed schema permits, 20 candidates is a reasonable initial limit;
increase it adaptively within a bounded search when useful context is missing.
This is candidate discovery, not permission to dump the corpus.

Wing filters are optional refinements for noise or suspected misses, not
mandatory federation across every active wing or an advance promotion gate.
Choose refinements by usefulness to the subject, independently of repository
ownership. For example, if the initial 20 results are all historical archive
leads, refine into the relevant active wing or room and adjust the bounded
limit to check current semantic context. Keep only useful candidates with
usable provenance; neither a full result limit nor a miss proves coverage.

For every candidate that may influence the task:

1. treat similarity only as candidate ordering;
2. fetch the complete drawer by exact ID;
3. complete the project drawer-link check and inspect sources and ownership;
4. verify it against current primary evidence when available;
5. label archive evidence as historical and weaker than active semantic
   memory.

Use the project graph only for typed drawer relations. General graph facts,
tunnels, and diaries are outside SolidStats recall and capture.

## Working coverage

Before each substantive subtask, identify its subject and intended operation,
method, or tool. Reuse complete applicable findings. A new task stage, method,
or failure can expose an uncovered need even when the subject is unchanged.
Search uncovered project needs before dependent analysis or action. Apply the
documented outage and no-memory gates when recall cannot proceed.
Independently governed sources retain their own access and lifecycle rules.

Keep task needs, authorized scopes, query refinements, fetched logical IDs,
source locators, applicable dated findings, uncertainty, conflicts, and remaining
gaps in working context. Distinguish checked findings, checked misses after the
scoped fallback, and incomplete or unavailable coverage. Restore missing
decision-critical evidence after compaction, resume, import, or handoff before
dependent work. Reuse intact coverage across replies and GSD stages.

## Evidence-seeded refinement

Seed the first queries from identifiers already present in the request: issue
keys, branch or commit names, endpoints, entities, services, exact errors, or
symptoms. Follow-up query terms may come only from:

- the user request;
- a relevant fetched drawer;
- a verified current primary source.

Refine the query, bounded limit, or wing/room scope while results change the
task model; stop when they repeat, become irrelevant, or add no useful context.
Archive leads remain historical and require current verification; their
visibility in search never makes them current authority.

## Scoped miss fallback

A semantic search miss is not proof that memory is absent. For likely relevant
scopes, including active or archive wings as useful:

1. retry with an alternate query seeded from current evidence;
2. inspect that wing's rooms;
3. list drawers in the likely wing and room using bounded pagination;
4. fetch plausible drawers by exact ID;
5. report no relevant memory only after these scoped checks fail.

Do not enumerate unrelated wings or dump the corpus to manufacture coverage.

## Related drawers

An active SolidStats drawer owns each meaningful outgoing relation in its text
under `Related drawers`. Use one line per relation:

```text
- <type> | solidstats_memory:<target logical drawer ID> | <one sentence explaining the relation>
```

Use a lowercase relation type such as `applies_to` or `contradicts`. Verify both
full records, their ownership, time, scope, and actual relationship before adding
a link. Automatically link verified material pairs discovered in ordinary work
or at capture under the project write policy. An active source may point to a
verified same-owner archive record when current primary evidence supports the
relationship and its historical scope. Include an exact current SolidStats
source locator in the archive-link explanation. Keep the archive read-only.
Cross-store relations remain outside this contract.

Use the authorized project graph as an index, with exact, owner-qualified
logical drawer IDs and a `drawer_link_<type>` predicate. The line in the active
source drawer is authoritative. Deduplicate by source, type, and target. Verify
the owning line and both directions after adding or retiring a relation.

Use `solidstats_change_drawer_link` with the exact source and target logical
IDs and the source's current revision. On an edit, review affected incoming
and outgoing relations. To retire a stale relation, operate on its active
owning drawer, which may differ from the original edited drawer. Verify that
the owning line and the derived edge are absent from active navigation. Preserve
valid historical context. An unavailable target or a search miss does not
establish that a relation is stale.

Use `solidstats_get_drawer_links` to check both directions for every distinct
full drawer fetched for task-shaped recall, including archive records and any
fetched drawer later discarded. Follow pagination to the end of the exact scope.
Previews and technical write readbacks are outside this trigger. Open only
authorized endpoints whose relation could affect the task and verify the owning
line before using it. If needed evidence for either endpoint or the owning line
cannot be confirmed, keep that relation unresolved and do not use it. Reuse
completed lookups to avoid cycles. Check applicable inline links even when
their index entries are missing. A healthy empty lookup
is complete unless other evidence shows an unresolved link. Report incomplete
lookups when discovered and pause work relying on the affected drawer until the
check succeeds. Primary-source work can continue independently.

## Source scope and knowledge destination

SolidStats project knowledge stays with its project owner even when another
project or a skill uses it. Reading another source does not transfer ownership
or make that source's repository rules apply here. This contract governs only
SolidStats memory; other sources and their knowledge owners follow their own
contracts, including access and capture authority.

For example, an external skill-design task may read a relevant SolidStats
convention under this contract without applying SolidStats Git rules to the
skill repository. The SolidStats-specific convention stays here.

## Durable capture gate

Before the first final handoff that closes a completed top-level task, classify
its verified semantic conclusions. Automatically add eligible new conclusions
after verification and deduplication. Capture only SolidStats project knowledge
useful beyond the task:

- an accepted decision;
- an API, data, parser, queue, or integration contract;
- a stable engineering convention;
- an operational invariant or procedure;
- a proven incident root cause and prevention lesson;
- migration state that future work must preserve.

If the task produced no independently durable conclusion, write nothing.

Capture eligible significant accepted decisions as self-contained historical
records even when a canonical file documents the current rule and its rationale.
The file owns the current rule. Include its precise locator in the drawer's
sources when it exists. An equivalent complete drawer is a no-op.
Before claiming coverage or no omissions, identify the complete equivalent
drawer or concrete exclusion for each historical decision and distinct reusable
finding. In each drawer, preserve the subject, reusable use case, conclusion,
classification, scope, primary evidence, and uncertainty. Record supported
event and verification dates separately. Keep unsupported dates or facts unknown.

Never store raw prompts, transcripts, reasoning, patches, source code,
generated code, logs, request dumps, credentials, personal information,
temporary status, passing-check narration, or raw GSD artifacts such as
`CONTEXT.md`, `PLAN.md`, and `SUMMARY.md`. Sensitive information and data whose
authorized audience is narrower than SolidStats memory stay in their approved
sources, as do mutable source-owned state and canonical operational rules.
Apply these exclusions before all writes, including edits and link text,
provenance, and metadata. Hold a write when sensitivity or authorized visibility
is unresolved.

Store one independent fact per drawer in this shape:

```text
Task: <stable completed task identity>
Outcome: <observable durable result>
Decisions: <durable decisions, or "None">
Validation: <checks and evidence>
Sources: <exact durable provenance>
Supersedes: <exact drawer ID, only when an approved correction requires it>
```

`Supersedes` is omitted for an ordinary new fact. Sources must use exact
repository and ref plus repository-relative paths, issue or commit IDs, live
schema endpoints, or other durable evidence. Never cite an ephemeral worktree
or private machine-local artifact path.

Resolve the exact canonical role wing and room before approval or writing.
Use `common` only for cross-role or supporting-repository conclusions. Check
verified historical aliases of that owner during deduplication where supported.
Reuse an equivalent record by its existing ID and destination. An ambiguous
alias or owner blocks the affected write. Do not mirror a fact across wings.

Before writing:

1. search the target wing for equivalent or conflicting content;
2. fetch relevant candidates;
3. stop the addition path if a complete equivalent fact exists;
4. stop the addition path on a conflict and resolve it through the correction
   flow;
5. call `mempalace_check_duplicate` before `mempalace_add_drawer`. Fetch any new
   plausible match and resolve it before adding. The scoped add must guard
   against duplicate insertion by competing writers;
6. after adding, fetch the returned logical ID and verify the canonical wing,
   exact room, complete content, provenance, classification, and absence of
   sensitive values;
7. apply and verify any authorized project link operations.

Do not call checkpoint, diary, general KG, tunnel, mining, sync, or bulk-delete
tools. Use only the scoped project operations for drawer relations.

## Ground accepted arrangements

Keep a remembered claim, its acceptance, permission to store it, and authority
to act separate. Record the precise choice and version, goal, what changes and
with what consequence, proposer, actual acceptance status, supported reasons
and considered alternatives, scope and duration, review conditions, and known
revisions or revocation. Include a durable source locator and minimal exact
acceptance evidence bound to its referent when permitted. Preserve the supported
decision time and timezone evidence separately from verification and storage;
do not infer missing details. Protect sensitive or source-only material.

Before applying a remembered arrangement, verify its primary evidence, scope,
and later revisions or establish independent authority from current instructions.
A direct instruction can supply evidence. Silence, tool success, summaries,
and a stored acceptance label cannot supply it. Ambiguous assent does not grant
standing authority. If evidence is insufficient, hold only the dependent action
and continue work with independent authority. Verify legacy records on use;
avoid bulk enrichment or invented historical evidence.

## Correction and deletion

The main agent may automatically correct or enrich the existing active drawer
when current primary evidence supports a change to the same conclusion. Use
`solidstats_edit_drawer_content`, the server-enforced content-only operation,
with the exact logical ID and expected current revision from the exact drawer
read. Preserve its owner, wing, room, classification,
valid provenance, and supported history. Verify the resulting content and
unchanged fields by exact ID. On a conflict, fetch and assess the current
record before reapplying a still-valid scoped edit. Leave unresolved conflicts
unwritten and report them. A memory edit grants no authority for the action it
describes.

Archive edits, relocation, whole-record invalidation, deletion, and other
changes outside that scope are excluded from automatic correction. For an
eligible curator-controlled change, require separate curator access and prepare
a candidate containing:

- the exact drawer ID;
- the current primary evidence;
- the exact proposed content, wing, or room change;
- the reason for the correction;
- affected owning link lines and graph edges when the change invalidates their
  endpoint or relationship;
- the verification query and read-back checks.

A curator presents a concrete batch preview. User approval authorizes only the
exact IDs and mutations shown in that batch. A changed batch requires new
approval. Only the authorized operator may perform a relocation, whole-record
invalidation, or deletion through the separate curator route after approval.
The curator verifies the result. Preserve the active drawer's identity and
valid provenance for corrections and include correcting sources. Re-fetch the
exact ID after every mutation and compare it with the approved batch. Archive
records remain immutable even in the curator flow.

Before invalidation or deletion, account for both directions of navigation in
the approved batch, including removal of affected lines from other active
owning drawers and retirement of their edges. Verify the approved link changes
and absence of active navigation, and reconcile partial outcomes before retrying.

Use the curator deletion route only for an exact duplicate, confirmed secret,
or erroneous active drawer whose exact ID and deletion received approval.
An operator-approved isolated UAT may remove its own disposable `uat-<nonce>`
records by exact ID. Verify absence by that ID after deletion. Archive drawers
remain immutable.

## Archive distillation

Archive distillation is a separate post-cutover phase. The main agent obtains
bounded, repository-owned archive shards and hands authorized evidence to
extraction agents. They return candidates without querying or writing memory.

Each candidate must include the exact archive wing and drawer ID, proposed
active owner and room, durable conclusion, legacy provenance, current sources
needed for verification, and confidence. Record shard coverage so completed
shards are not rescanned.

Deduplicate candidates against active memory and each other. A curator verifies
surviving candidates against current evidence. Promotion creates a new active
semantic drawer; it never moves or changes the archive drawer. Most archive
records may remain unpromoted.

## Acceptance invariants

- `solidstats_memory` is the only SolidStats MCP namespace.
- Other stores do not substitute for SolidStats project memory; their own
  contracts govern independently relevant sources.
- Recall follows the subject across the selected palace with bounded adaptive
  limits; wing filters refine noise or misses rather than mandate federation.
- External recall loads this source contract without importing repository rules.
- Archive lookup remains historical, verified against current sources, and read-only.
- Relevant drawers are fetched and source-checked before use.
- Semantic miss fallback is bounded and wing-scoped.
- Only exact typed drawer links use the project graph. General graph facts,
  tunnels, diaries, raw GSD artifacts, and agent wings stay outside memory.
- Durable capture writes one verified fact once; no conclusion means no write.
- Recall sources, knowledge owners, and instruction scopes remain distinct;
  SolidStats project knowledge stays with its project owner.
- Automatic corrections are source-backed, revision-checked, content-only
  changes to active drawers. Curator changes require exact preview, approval,
  mutation, and readback.
- Explicit no-memory mode disables every memory path. Ambiguous writes are
  reconciled before retry and incomplete operations are reported.
- UAT creates no permanent data.
- Every consumer repository carries the same accepted contract version.
