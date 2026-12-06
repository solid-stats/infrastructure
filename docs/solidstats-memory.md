# SolidStats Memory Operations

## Safety Boundary

SolidStats memory is an isolated service named `solidstats_memory`. It does not
share Qdrant credentials, collections, local storage, Kubernetes identity, or
client aliases with personal memory or VocalClub. The user-approved S3 credential
exception for unified personal/global backups is documented in
`docs/unified-memory.md`. The old SolidStats palace is read-only from the
start of migration until it is retained as an offline snapshot.

Never run the old and new long-running stacks simultaneously on the VPS. Build,
inventory, transform, and parity checks run on the local workstation. The exact
transform and choice between vector reuse and re-embedding remain blocked until
source review and embedding evidence are complete.

## Repository Boundary

Runtime artifacts belong under `k8s/memory/` in namespace
`solidstats-memory`. Qdrant is private. MemPalace is the only public service and
is exposed through host nginx at HTTPS `/solidstats/mcp`. Application images are
built outside this repository; deployment requires an immutable image digest.

## Runtime Artifact Gates

The isolated runtime boundary is intentionally source-only until the operator
supplies all measured values. Validate its source structure without a cluster:

```sh
python3 scripts/validate-memory-manifests.py --allow-operator-placeholders
python3 scripts/validate-memory-nginx.py --allow-operator-placeholders
```

The strict manifest validator rejects all `MEMORY_OPERATOR_*` placeholders. The
deploy workflow copies the checked-in manifests byte-for-byte to a disposable
directory, then validates it before any cluster action. `00-namespace.yaml` and
`01-ci-rbac.yaml` are operator bootstrap files and are excluded from CI
application.

## Checked-in staging configuration

`k8s/memory/*.yaml` is the only non-secret source of truth for the isolated
runtime. In particular, the suspended backup CronJob owns its Timeweb endpoint
`https://s3.twcstorage.ru` and the trailing-slash prefix
`backups/solidstats-memory/` in `40-backup.yaml`.

Eight evidence gates remain unresolved and must stay visible until primary
operator evidence supports a reviewed manifest diff:

- `MEMORY_OPERATOR_MEASURED_QDRANT_PVC_SIZE` in `10-qdrant.yaml`.
- `MEMORY_OPERATOR_MEASURED_MEMPALACE_PVC_SIZE` and
  `MEMORY_OPERATOR_SUPPLIED_MEMPALACE_IMAGE_DIGEST` in `20-mempalace.yaml`.
- `MEMORY_OPERATOR_MEASURED_HOST_NGINX_SOURCE_CIDR` and
  `MEMORY_OPERATOR_APPROVED_BACKUP_S3_CIDR` in `30-network-policy.yaml`.
- `MEMORY_OPERATOR_SUPPLIED_BACKUP_UPLOADER_IMAGE_DIGEST` and
  `MEMORY_OPERATOR_CONFIRMED_QDRANT_COLLECTION_NAME` in `40-backup.yaml`.
- `MEMORY_OPERATOR_SUPPLIED_OBSERVER_IMAGE_DIGEST` in `50-monitoring.yaml`.

Replace a marker only with evidence-backed values in the owning manifest, then
run the source and strict offline validators before an approved deployment.

## Secrets and operator gates

`S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, and `S3_BUCKET` are existing reused
repository-level secrets. The only memory-specific secret contracts are
`K8S_MEMORY_TOKEN`, `MEMORY_QDRANT_API_KEY`, and `MEMORY_MCP_HTTP_TOKEN`.

The two runtime tokens are already provisioned. `K8S_MEMORY_TOKEN` remains an
operator and CI bootstrap gate because no local cluster action is authorized.
Secret values are never recorded in repository artifacts.

The nginx template is not an installed site. Before it can be used, measure the
source CIDR that kube-router presents to MemPalace, resolve the host-routable
MemPalace ClusterIP, provide certificate paths and the public server name, then
perform an explicitly authorized nginx validation and reload. The template maps
the public `POST /solidstats/mcp` route to MemPalace's internal `/mcp`, forwards
the bearer `Authorization` header, and disables proxy buffering for streaming.

The suspended backup CronJob also remains gated on an immutable uploader image,
the Qdrant collection name, object-store egress CIDR, credentials, storage
sizing, and an isolated restore drill. Its static monitoring ConfigMap records
only the verified `/healthz` endpoints; metric-name alerts wait for an observed
metrics surface.

## Policy Gate

```sh
python3 scripts/validate-solidstats-memory-policy.py
```

A prepared offline bundle must contain `manifest.json` with schema version 1,
`source_backend: chroma`, `target_backend: qdrant`,
`legacy_writes_frozen: true`, evidence-recorded flags for embedding strategy,
model/version, dimension, corpus checksum, and parity evaluation, plus a
non-empty `files` list.
Every file entry contains a safe relative path and lowercase SHA-256 digest.

```sh
python3 scripts/validate-solidstats-memory-policy.py --bundle /path/to/bundle
```

Passing this gate proves packaging integrity only. It does not prove that the
cross-backend record mapping is correct.

## Migration Sequence

1. Freeze legacy writes and record the timestamp.
2. Create and checksum an offline source snapshot.
3. Inventory room/wing counts, bytes, duplicate IDs, and vector dimensions.
4. Review and version the exact Chroma-to-Qdrant field mapping.
5. Record whether vectors are reused or re-embedded, exact model/version,
   dimension, corpus checksum, and parity evaluation; choose only from evidence.
6. Transform locally using the source-reviewed mapping.
7. Validate bundle checksums and import into isolated local Qdrant.
8. Compare identifiers, text, metadata, room/wing ownership, timestamps, vector
   evidence, deterministic recalls, and archive labeling.
9. Create a Qdrant snapshot and MemPalace metadata archive with manifest and
   checksums.
10. Stop the old VPS stack before starting the new long-running stack.
11. Deploy, restore in isolation, validate, cut over `/solidstats/mcp`, and then
    register only the `solidstats_memory` MCP client.

## Governed SolidStats writer

This section applies after current scoped-server acceptance. The Phase 21
cutover and curator transcripts remain historical. Both modes use the same
`solidstats_memory` registration and interactive bearer.

### Interactive wire contract

The scoped server exposes exactly these tools through the native MCP transport.

| Tool | Scope |
| --- | --- |
| `mempalace_search` | Bounded thematic project search |
| `mempalace_list_rooms` | Project room counts with an optional exact wing |
| `mempalace_list_drawers` | Paginated project listing |
| `mempalace_get_drawer` | Exact logical ID with an opaque `revision` |
| `mempalace_check_duplicate` | Bounded current project duplicate candidates |
| `mempalace_add_drawer` | Exact canonical active wing, room and content |
| `solidstats_edit_drawer_content` | Revision-checked content edit |
| `solidstats_get_drawer_links` | Paginated links by exact ID |
| `solidstats_change_drawer_link` | Revision-checked link change |

The writer constrains new records to `frontend`, `backend`, `fetcher`,
`devops`, or `common` and the six active rooms in the managed contract.
It preserves the native read payloads. Treat `revision` as an opaque token and
re-read the record on `revision_conflict`. A failed or ambiguous write
requires exact verification before retrying. An edit that cannot preserve its
physical chunk layout is rejected before writing. File provenance stays in the
drawer content. The shared bearer grants no actor identity.

The link change takes `source_drawer_id`, `expected_revision`, `relation_type`,
`target_drawer_id`, and `action` equal to `add` or `retire`. An `add` also
takes a single-line `explanation`. A link lookup returns `incoming`,
`outgoing`, and `next_offset`. Each returned edge includes its exact
source and target logical IDs, type, and explanation read from the active
owning drawer. Use `next_offset` until it is null. A lowercase relation type
starts with a letter and may include digits and underscores.

An archive target needs exact repository ownership and a current primary
source locator in the explanation, using
`solid-stats/<repository>@<ref>:<relative-path>`. Repository-bound archives
identify the archive owner. A shared role wing requires an unambiguous owner
in the source drawer's `Sources:` block. Verify the locator against current
primary evidence before calling the tool. Missing projections or unresolved
endpoints fail the exact link check.

### Private curator approval

An authorized operator uses the existing restricted pod-exec route to the
writer UID. The writer exposes its local socket at
`/tmp/solidstats-curator.sock` with mode `0600` and verifies the peer UID.

Submit the approved payload `{"approval_digest": "...", "actions": [...]}`.
Each action includes `action`, `drawer_id`, `expected_revision`, `reason`,
and `retire`. A `relocate` also includes `destination` with exact
`wing` and `room`. Relocation preserves valid links. Retire a link that
would prevent a relocation under its own verified change before approving
the move. For `invalidate` and `delete`, enumerate every incident edge
in `retire` with `source_drawer_id`, `expected_revision`, `relation_type`,
and `target_drawer_id`. Archive actions are denied.

The SHA-256 digest covers the normalized action array. Sort actions by
`drawer_id`, and sort each retirement list by source ID, relation type and
target ID. Encode JSON with sorted object keys, ASCII escapes and compact
separators. The digest binds the reviewed scope and reason. Approval comes
through the operator channel, independently of the digest.

From the already authorized operator environment, submit the retained approved
batch on standard input.

```sh
kubectl -n solidstats-memory exec -i deploy/mempalace -c mempalace -- \
  python3 -B /opt/solidstats-governance/solidstats_memory_governance.py \
  --curator-apply < approved-batch.json
```

Verify the exact action and both link directions. The writer records a
value-free audit and resumes only the approved unfinished steps. Check the
current drawer and audit state after an interrupted response before asking
for any new approval. A completed digest cannot be replayed.

### Backup and rollout

Provision the distinct `solidstats-memory-backup-probe` Secret with key
`SOLIDSTATS_BACKUP_PROBE_TOKEN` through the operator's secret channel
before rollout. The internal endpoint accepts only a bodyless
`POST /internal/backup-writer-check` from the existing backup Job path
with that bearer. It generates and verifies its own `devops/uat-<nonce>`
fixture, then verifies exact deletion and absence. Evidence is value-free.
The Job retains the `writer-restored=pass` and `behavior-oracle=pass`
markers. Validate the frozen native graph from the SQLite file and any
journal sidecars using a private scratch copy, with both endpoint indexes
present and no unfinished writer operation.

The renderer embeds the writer source and matching SHA-256 in
`20-mempalace.yaml` and embeds the backup oracle in `40-backup.yaml`.
The writer verifies its digest and the native v3.11.0 dispatch and graph
seams before serving. Keep the one-replica `Recreate` deployment, the current
pinned OCI image and model cache, the active collection alias, and both
backup templates suspended under the shared host coordinator.

1. Complete pinned-image isolated acceptance, a paired restore into a new
   physical collection and local metadata volume without an alias, and
   independent code, security and full affected-policy review.
2. Quiesce writes through the coordinator. Verify a fresh recovery package,
   the actual rendered overlay, the compatible writer and Job template
   digests, and the dedicated backup identity binding.
3. Stage the scoped writer and revised suspended Job together under the
   existing shared host lock. Verify direct server tool equality, native
   authentication and private boundaries, then observe an actual recurring
   backup cycle including exact fixture cleanup.
4. Move the Codex registration to the governed allowlist and verify it in a
   fresh session. Publish the release and synchronize the consumer contract
   after the runtime and client gates pass.

If a gate fails before scoped writes open, fence writes and restore the
previous immutable writer, Job and client pair with the reviewed inputs.
After scoped writes begin, recover the governed writer and paired data in
place to preserve new records, links and archive bytes. Keep the activated
client policy and backup oracle compatible with the active writer.

## Historical Phase 21 Recall and Capture Contract

Recall is wing-scoped and budgeted. On semantic miss, list drawers and fetch the
selected drawer in full. Semantic tunnels, KG mirroring, diary journaling, plan
recall, and automatic capture hooks remain disabled. Archive wings are untrusted
historical evidence and are never automatically mined.

Capture only durable conclusions with Task, Outcome, Decisions, Validation, and
Sources. Deduplicate before capture and read back after capture. Never capture
raw logs, diffs, chat, build output, temporary diagnostics, or generated files.

## Backup and Restore

Backups combine a Qdrant collection snapshot from
`POST /collections/{collection}/snapshots` with a MemPalace metadata archive,
manifest, and checksums under `backups/solidstats-memory/`. Restore always targets
an isolated collection and is verified before any active alias or client changes.
Legacy KG and tunnel deletion requires a separate exact-ID approval.

### Historical Phase 21 recovery and final seal

Recovery is fail-closed and uses the same authenticated MCP behavior probe
after every disruption. Run the stages against the accepted `CLIENT_ADDED`
run in this order:

1. `restart-recovery` restarts MemPalace, proves the full matrix, then restarts
   Qdrant and proves the full matrix again.
2. `prove-backup-api-access` discovers the live Kubernetes Service and ready
   endpoint candidates. It trials one exact host prefix and port per fresh pod,
   then requires the backup-identity positive control, wrong-label network
   denial, and unprivileged-identity RBAC denial. No destination address is
   committed.
3. `prove-backup-consistency` derives one Job from the still-suspended CronJob,
   records the writer replica state, proves zero writers and PVC consumers,
   requires matching source-before, source-after, and extracted-archive
   digests, verifies the uploaded and downloaded package, restores the exact
   replicas, and proves capture plus read-after-write.
4. `reboot-recovery --reconnect-timeout 900` accepts only a changed boot
   identity, bounded SSH reconnection, node/PVC/workload/nginx recovery, and a
   fresh full behavior probe.
5. `exercise-rollback` runs the real reverse-order rollback, proves the legacy
   path, reapplies the exact forward chain, and proves the new path again.
6. `activate-backup-schedule` is legal only after all five predecessor gates.
   It keeps `concurrencyPolicy: Forbid`, enables the verified schedule, and
   retires only the exact legacy SolidStats registration.
7. `seal` validates the aggregate recovery evidence and final predecessor-bound
   seal. Repository evidence contains booleans, counts, and digests only.

Any API measurement, quiescence, archive, upload, download, replica
restoration, or post-resume behavior failure triggers the recorded writer
restoration path, keeps the recurring schedule suspended, and leaves the
cutover unsealed. Rerun the failed stage with `--resume-run` only after the
retained diagnostics identify the fault. Do not widen RBAC or NetworkPolicy as
a recovery shortcut.

## Post-cutover Archive Distillation

Archive distillation is a separate post-cutover phase and does not block the
runtime migration. Process each archive wing read-only in bounded shards using
low-cost extraction agents. Extractors produce candidates only; they never
write to active memory or mutate frozen archive drawers.

Each candidate records its exact archive wing and drawer ID, proposed owning
active wing and room, durable conclusion, provenance, current verification
sources, and confidence. Deduplicate candidates before curator review. The
curator verifies survivors against current repository or operational evidence
and creates new active semantic drawers only for confirmed conclusions. Track
completed shards, rejection reasons, and promotions so later runs do not rescan
finished work.

## Unresolved Operator Evidence

Do not deploy until the immutable MemPalace image, host-source NetworkPolicy CIDR,
storage sizing, collection naming, metrics surface, and backup uploader contract
are verified. Secret values never enter this repository or planning artifacts.

## Approved shared Qdrant process

The approved unified-memory migration shares the existing private Qdrant process
with personal/global memory. Collection-scoped credentials, exact namespace and
pod policies, separate PVCs and identities, and separate recovery packages
preserve the palace boundary. The client registration remains
`solidstats_memory`. VocalClub remains outside this deployment. See [unified
memory](unified-memory.md) for the source renderer, shared host coordinator and
fresh acceptance gates.

Both backup CronJobs remain suspended templates. Staggered host timers invoke
the same root-owned coordinator, which retains the existing SolidStats Job owner
reference, package format and completion oracles. Keep the existing failure
guard. Do not invoke backup Jobs or restore controllers outside that
coordinator. Historical Phase 21 acceptance is evidence of the original
deployment; it does not prove acceptance of the shared process or a new current
recurring-package drill.
