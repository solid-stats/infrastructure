<!-- markdownlint-disable MD013 -->

# SolidStats memory adapter for GSD

## Applicability

Read this file completely only when the current repository contains
`.planning/config.json`. The sibling `MEMORY.md` contract remains authoritative
for scope, ownership, recall, capture, safety, correction, and failure behavior.

## Native capability is deliberately disabled

Every synced SolidStats GSD config must retain this fail-closed native block:

```json
{
  "mempalace": {
    "enabled": false,
    "memory_mode": "augment",
    "wing": "<primary role wing from the manifest>",
    "recall_on_discuss": false,
    "recall_on_plan": false,
    "capture_artifacts": false,
    "mirror_kg": false,
    "cross_project_tunnels": false,
    "diary_journal": false,
    "auto_capture_hooks": false
  }
}
```

`enabled: false` disables only GSD's incompatible generic MemPalace
capability. It does not disable the `solidstats_memory` MCP or this adapter.

Do not run `gsd-mempalace-recall`, `gsd-mempalace-capture`, generic
execute-wave problem capture, or `gsd-mempalace-curator`. Do not create a
`MEMORY-RECALL.md` artifact. The generic handlers use the wrong server
namespace, raw artifact capture, unsupported rooms, KG, diary, and tunnel
semantics.

## No-memory gate

Before a probe, recall, or any other project memory I/O, apply the explicit
no-memory gate in `MEMORY.md`. It covers every GSD entry point, including
delegated work, resume, semantic closure, and recovery.

## Coordinator-owned recall

The main GSD coordinator owns the thematic recall from `MEMORY.md` throughout
the top-level GSD task. Run the initial search:

- before discussion questions for discuss-oriented entry points;
- before the first specialist for execute, verify, review, ship, quick, fast,
  debug, and any future entry point that has not already recalled;
- before a directly invoked plan when its needs lack applicable verified
  context. Inject the filtered results directly into the planner prompt;
  never create a separate plan-recall artifact.

Reuse verified discussion context in planning or execution when it covers the
current need. Check coverage before each substantive subtask. Fill uncovered
needs and restore lost decision-critical evidence under `MEMORY.md`. A resumed
or compacted task keeps the same top-level ownership.

Run the initial thematic search in the first eligible tool batch after loading
the project contract and resolving scope. Check links after full drawer recall
under `MEMORY.md`. Fold relevant, verified facts into the discussion and
owner-native `CONTEXT.md` when discussion owns that artifact. For other entry
points, pass a compact memory context block directly to the specialist. Include
drawer IDs, owning wings, sources, dates, uncertainty, and any material gaps.

Subagents and GSD specialists must not independently query or mutate SolidStats
memory.

## Semantic closure

Wave completion does not trigger capture. Raw plans, summaries, problem lists,
review reports, and verification files remain in `.planning` only.

Before the first final handoff that closes the top-level GSD task, the main
coordinator runs the `MEMORY.md` durable capture gate. Capture only new verified
semantic conclusions. A routine plan, execution, or passing verification with
no durable conclusion produces no drawer.

A long workflow may safely defer capture until top-level closure because its
verified intermediate state remains in committed GSD artifacts. Do not create
partial memory merely to survive a wave boundary.

The main coordinator owns scoped correction and link operations under their
triggers in `MEMORY.md`, including verified pairs discovered during work.
Escalate corrections outside automatic scope to the project curator. A GSD
ship operation must not dispatch the generic MemPalace curator.

## Failure behavior

If `solidstats_memory` is unavailable, follow the one-retry and primary-evidence
fallback contract in `MEMORY.md`. Apply its gates for incomplete link lookups
and ambiguous writes. GSD can continue independently from current primary
evidence. It must not substitute another store, generic CLI, flat memory, or
local outbox for SolidStats project memory.
