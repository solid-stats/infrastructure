---
phase: quick-261206-hbz
plan: "261206-hbz"
subsystem: infra
tags: [solidstats-memory, mempalace, qdrant, sqlite, mcp, recovery]
requires:
  - phase: "21.1"
    provides: Verified historical SolidStats MCP registration and curator client policy
provides:
  - Exact scoped SolidStats writer with revision-checked drawer content
  - Native bidirectional project drawer links and restart reconciliation
  - Private approved curator operation and separate backup writer check
  - Paired isolated restore and rollout handoff
affects: [solidstats-memory, shared-memory-backup, client-policy, archive-distillation]
actuals:
  tokens: 64308
  tasks: 3
  commits: 6
commits: 6
plan_head_before: c5bda3976164183b7018022b1353f089f5db3038
plan_head_after: 84a4a54eb2cc71c10a3c904d4597c47748be40f6
tech-stack:
  added: []
  patterns: [native MCP delegation, opaque revisions, SQLite link projection, local operator socket]
key-files:
  created:
    - scripts/solidstats_memory_governance.py
    - tests/test-solidstats-memory-governance.py
  modified:
    - docs/solidstats-memory.md
    - k8s/memory/20-mempalace.yaml
    - k8s/memory/40-backup.yaml
    - scripts/configure-solidstats-memory-client.py
    - scripts/probe-solidstats-memory.py
    - scripts/render-memory-manifests.py
    - scripts/solidstats_memory_backup_oracle.py
    - scripts/validate-memory-manifests.py
    - tests/test-memory-cutover-contract.py
    - tests/test-memory-runtime-contract.py
key-decisions:
  - Preserve the deployed image and the existing interactive registration.
  - Bind source and rollout SHA-256 through the existing manifest renderer.
  - Keep relation commentary only in the active owning drawer.
  - Use a distinct backup-only Secret and a private pod-local operator route.
requirements-completed: [ISO-01, ISO-03, MIG-03, MIG-04, MIG-05, OPS-02, OPS-03, OPS-05, CUR-06, CUR-07]
duration: "53m18s elapsed from first RED commit through review-gap fix"
completed: 2026-12-06
status: complete
---

# Phase Quick Plan 261206-hbz Governed SolidStats Memory Summary

The scoped writer, exact drawer links, curator channel and recurring backup
check passed isolated acceptance on the deployed MemPalace and Qdrant images.
Independent verification passed on 84a4a54. Live deployment, recurring backup,
client activation, and consumer synchronization remain separate release gates.

## Task commits

<!-- markdownlint-disable MD013 -->

| Task | Commit | Result |
| --- | --- | --- |
| 1 RED | `7859e4b` | Reproduced the unfenced native registry |
| 1 GREEN | `92a56dd` | Scoped native transport, exact reads and content revisions |
| 2 RED | `5a84acf` | Reproduced the missing exact drawer-link operation |
| 2 GREEN | `1470d0f` | Exact indexed links, private curator and backup identity, governed client policy |
| 3 | `470ddbb` | Paired recovery, suspended Job wiring and runbook |
| Review fix | `84a4a54` | Preserve existing revision history and verify exact edit outcomes |

<!-- markdownlint-enable MD013 -->

Both RED records received `RED_EVIDENCE_OK`. The pinned real transport
initialized successfully and failed each intended assertion. The committed
Task 1 tracer passed all five tests before Task 2 started.

## Verification at implementation head

<!-- markdownlint-disable MD013 -->

| Command | Result |
| --- | --- |
| `python3 -B tests/test-solidstats-memory-governance.py --isolated` with the image and digest flags below | 12 passed |
| `python3 -B tests/test-memory-runtime-contract.py` under UID/GID 1000 | 58 passed |
| `python3 -B tests/test-memory-cutover-contract.py` | 84 passed |
| `UNIFIED_QDRANT_BINARY=â€¦ python3 -B tests/test-unified-memory.py` | 23 passed including two native authorization/recovery cases |
| `python3 -B tests/test-shared-memory-coordinator.py` | 10 passed |
| `python3 -B scripts/validate-memory-manifests.py --allow-operator-placeholders` | 35 resources validated |
| `python3 -B scripts/validate-memory-nginx.py --allow-operator-placeholders` | Templates and operator input contract validated |
| `markdownlint-cli2 docs/solidstats-memory.md` and `git diff --check` | Passed |

<!-- markdownlint-enable MD013 -->

The isolated governance runner accepts these immutable image inputs.

```sh
python3 -B tests/test-solidstats-memory-governance.py --isolated \
  --mempalace-image unified-mempalace:3.11.0-preserved-model \
  --mempalace-digest sha256:de3f4f4498c722230e4a45026338b23ab86912bf9e8676fa2b01ee608e53fe71
```

The runner uses the manifest's Qdrant digest
`sha256:51ba04282d5c43568bd0ba8cd85212e603dea473bf56df76fe01cff4d33f511e`
and the image's baked offline embeddinggemma snapshot
`5090578d9565bb06545b4552f76e6bc2c93e4a66`. The exact native Qdrant binary
reported v1.20.2. The tests used disposable local volumes and a private network
with synthetic credentials.

The paired restore passed after stopping the writer. It checked the
recurring package inventory and checksums, restored the Qdrant snapshot
to a new physical collection, verified exact stored payloads and vectors,
restored metadata to a separate volume, and confirmed the alias inventory did
not change. The original backend marker rejected the new binding before import.
The restored writer returned the exact active drawer, unchanged archive drawer
and both indexed directions after restart. Its backup-only check again verified
create, read, scope, delete and absence.

Crash cases covered the link intent before the drawer write, the persisted
drawer before projection, the projected index before the client response, an
approved incoming-link retirement before curator completion, and backup
fixture cleanup before a new listener became healthy. The ordinary edit tests
covered competing revisions, persistent Aâ†’Bâ†’A detection, legacy chunk
metadata, protected identity fields, archive immutability and direct
server rejection of native update and delete. The curator tests covered an
altered digest, stale revision, replay, omitted incoming-link retirement and
archive rejection.

## Release inputs

<!-- markdownlint-disable MD013 -->

| Artifact | SHA-256 |
| --- | --- |
| `scripts/solidstats_memory_governance.py` | `bea21733dea4c59486a9643b5ad90493b9741cc2174387ef45f6d36946d2daf9` |
| `scripts/solidstats_memory_backup_oracle.py` | `3cf42183b2577683f483a0dd8de809992673c6f5f46095daaf7eca1caf1063af` |
| `k8s/memory/20-mempalace.yaml` | `4ba8f1b5873c3c178115dee52fe601e4d63d815d3d22c0ed3952daf78aa6d6e5` |
| `k8s/memory/40-backup.yaml` | `c454c6a2ea5b16203ce3b6d2b0e1239e34c1ce1ec255872006391f9c4ff37d27` |

<!-- markdownlint-enable MD013 -->

## Deviations and issues

- [Rule 2] The private backup route needed a distinct secret reference in
  the writer manifest. The same key is referenced by the verifier alone on
  the Job side. The Job verifier retains both existing completion markers.
- [Rule 1] The governed client transition exposed CRLF loss in the existing
  policy scanner. The same scanner now accepts CRLF and preserves untouched
  bytes. Historical policy transitions retain their original semantics.
- [Rule 3] The first runtime-contract run used the default WSL root account.
  Running it as the fixture's required Linux UID/GID 1000 resolved its
  pre-existing bootstrap ownership failures.
- The initial escalated curator edit was rejected. The user explicitly
  approved exact implementation and isolated synthetic testing. The retry
  was approved and no live operation was part of this execution.

## Independent verification gap follow-up

The pinned baseline accepted omission of a structured Revisions section at
the exact current revision. A subsequent write with that revision conflicted,
confirming the omitted-history edit had advanced the drawer revision.

The corrected writer preserves the existing section and entry text. The
isolated transport test rejects omission, replacement, truncation and a
duplicate section, with the exact record and revision unchanged after each
attempt. Appending a history entry and a separate legitimate content edit
both survive exact readback at new revisions. Only the derived payload and
writer SHA-256 changed in the manifest.

The entire pinned integration suite passed in 87.207 seconds, including the
paired restore and independent role boundaries. The runtime, client, unified,
and coordinator suites also passed at the corrected content. The independent
verifier owns the new verdict against this head.

## Coordinator gates

The runbook contains the exact client policy, operator request, backup
credential reference and rollout/rollback order. Before activation, complete
independent code, ASVS Level 2 security, and full affected-policy review.
Provision the dedicated `solidstats-memory-backup-probe` Secret with key
`SOLIDSTATS_BACKUP_PROBE_TOKEN`, confirm the actual rendered overlay, and
verify the live recovery package and recurring Job under the shared lock.
Verify the fresh Codex tool registry after switching the client and before
publishing and synchronizing the governance contract. No live verification,
publication, or production mutation is claimed by this execution.

## Self-Check: PASSED

All 12 implementation files and all six commits are present at the
recorded implementation head. The delegated worker left STATE, ROADMAP,
requirements and plan metadata ownership with the coordinator.
