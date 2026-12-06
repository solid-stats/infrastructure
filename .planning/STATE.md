---
gsd_state_version: "1.0"
milestone: v4.0
milestone_name: SolidStats Memory Isolation
current_phase: "21.1"
current_phase_name: curator-update-surface
status: complete
stopped_at: Completed 21.1-02-PLAN.md
last_updated: "2026-12-06T06:52:19.844Z"
last_activity: "2026-12-06 â€” Completed quick task 261206-hbz: Govern SolidStats memory writes and links"
state_head: 84a4a54eb2cc71c10a3c904d4597c47748be40f6
progress:
  total_phases: 5
  completed_phases: 4
  total_plans: 21
  completed_plans: 21
  percent: 80
last_activity_desc: Phase 21.1 verified complete; Phase 22 remains unstarted
---

<!-- markdownlint-disable MD013 MD033 -->

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-06-11)

**Core value:** Staging must be reproducible, backed up, and safe to run end-to-end before it is used to produce or compare new statistics.
**Current focus:** Phase 21.1 — curator-update-surface

## Current Position

Phase: 21.1 (curator-update-surface) — COMPLETE
Plan: 2 of 2
Status: Verified complete
Last activity: 2026-12-06 â€” Completed quick task 261206-hbz: Govern SolidStats memory writes and links

**Phase 21 completion evidence:**

- Isolated restore parity: 19,534 records with a deterministic four-member
  backup package and verified Timeweb S3 round-trip.

- Reversible cutover: authenticated MCP behavior, restart, one VPS reboot,
  actual rollback, and forward replay all passed.

- Final runtime: `solidstats_memory` active, legacy client retired, Qdrant
  private, recurring backup active with `Forbid`, and host guard enabled.

- Quality gates: 224/224 tests, final code review PASS, ASVS Level 2 SECURED
  with 18/18 threats closed, and 13/13 goal-level must-haves verified.

**Plan 20-07 completion evidence:**

- Summary: `20-07-SUMMARY.md` at `888e960`.
- Four TDD commits plus the summary commit: five commits total.
- All 30 offline tests, compile, CLI help, and policy/validator zero-diff gates passed.
- Timestamp precedence/normalization, target routing, legacy labels, excluded-source disposition, and preservation representation remain unresolved for the blocking Plan 20-08 human checkpoint.

**Plan 20-09 completion and value-free exact-image evidence:**

- All 34 offline tests, compile, CLI help, policy validation, and policy/validator zero-diff gates passed.
- The pinned exact image ran with networking disabled and emitted only the successful contract-validation line.
- The inventory completed 19,555 records with a matching number of vectors, matching private line totals, exactly four expected private files, restrictive directory and file modes, matching cross-artifact checksums, and a fresh authoritative snapshot-digest match.
- Schema version 1, the private-evidence marker, and shape evidence were present. Temporary container and probe artifacts were removed; the immutable snapshot and successful private inventory remain retained for Plan 20-04.
- No corpus values, identifiers, metadata values, documents, vectors, paths, credentials, or secrets were copied into repository evidence.
- Timestamp precedence/normalization, wing mapping, room/archive treatment, agent/other-wing disposition, and preservation representation remain unresolved. No mapping decision was selected; Plan 20-08 remains the later blocking human checkpoint.

**Plan 20-04 completion and sanitized source evidence:**

- The exact MemPalace v3.5.0 image inventoried the read-only immutable snapshot with networking disabled.
- The source, unique-ID, and vector counts are each 19,555; four private outputs remain retained with directory mode `0700` and file mode `0600`.
- Two independent post-inventory exact-image check-only runs passed, and private output plus snapshot-manifest hashes match `20-SOURCE-INVENTORY.json`.
- The recursive privacy validator rejected a secret key, corpus fragment, metadata value, vector, query, and absolute path. The proof contains allowlisted aggregate data only.
- No mapping contract was created or approved. Plan 20-08 is now the blocking human checkpoint; Plans 20-05 and 20-06 must not run first.

**Plan 20-08 approved mapping contract:**

- The explicit `approve-complete-contract` decision is bound to the exact
  current source-inventory file digest and a canonical approval digest.

- Source timestamps, legacy rooms, source metadata, identifiers, document
  bytes, and reused vectors remain lossless under the approved rules.

- Registry-backed platform wings route to their public archive wings; shared
  `SolidStats` routes to `SolidStats-archive`.

- Agent and other-wing records remain retained outside target import. Plan 20-05
  completed the transform/import; Plan 20-06 now owns parity evidence.

**Plan 20-05 transform and isolated import:**

- The exact v3.5.0 transform used the approved contract and current source proof,
  then imported deterministic bounded batches into a fresh loopback-only target.

- The retained target passed empty-target, pinned-image, schema, acknowledgement,
  final-count, run-ID, and target-ID-set-digest evidence without publishing private data.

- Plan 20-06 completed and verified local field, ID, vector, and ANN recall parity;
  pass-only cleanup removed the disposable target.

## Performance Metrics

**Velocity:**

- Total plans completed: 19/19 (defined milestone plans)
- Average duration: N/A
- Total execution time: 0.0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
| ------- | ------- | ------- | ---------- |
| 07 | 4 | - | - |
| 08 | 3 | - | - |
| 09 | 1 | - | - |
| 19 | 6 | - | - |
| 20 | 9 | - | - |
| 21 | 4 | - | - |

**Recent Trend:**

- Last 5 plans: none
- Trend: N/A

*Updated after each plan completion*
| Phase 06-kubectl-native-cd P06-01 | 10m | 2 tasks | 2 files |
| Phase 06-kubectl-native-cd P06-02 | 2 | 1 tasks | 1 files |
| Phase 07-edge-automation P07-01 | 150 | 2 tasks | 3 files |
| Phase 07-edge-automation P07-02 | 120 | 2 tasks | 3 files |
| Phase 07-edge-automation P07-03 | 117 | 2 tasks | 2 files |
| Phase 07-edge-automation P07-04 | 60 | 1 tasks | 1 files |
| Phase 08-automated-restore-drill P08-01 | 88 | 2 tasks | 2 files |
| Phase 08-automated-restore-drill P08-02 | 10 | 1 tasks | 1 files |
| Phase 08-automated-restore-drill P08-03 | 52 | 1 tasks | 1 files |
| Phase 09-web-runtime-wiring P09-01 | 10 | 2 tasks | 4 files |
| Phase 10-s3-lifecycle-retention P10-01 | 15 | 3 tasks | 4 files |
| Phase 10-s3-lifecycle-retention P10-02 | 10 | 1 tasks | 1 files |
| Phase 10-s3-lifecycle-retention P03 | 10 | 2 tasks | 2 files |
| Phase 11-production-cutover P01 | 20 | 1 tasks | 1 files |
| Phase 11-production-cutover P02 | 25 | 2 tasks | 2 files |
| Phase 12 P01 | 186 | 3 tasks | 3 files |
| Phase 12 P02 | 296 | 3 tasks | 3 files |
| Phase 12 P03 | 273 | 3 tasks | 6 files |
| Phase 13 P01 | 5 | 3 tasks | 3 files |
| Phase 13-deploy-pipeline-metrics-stack P02 | 35 | 2 tasks | 8 files |
| Phase 13-deploy-pipeline-metrics-stack P03 | 20 | 2 tasks | 7 files |
| Phase 13 P04 | 18 | 3 tasks | 3 files |
| Phase 14 P01 | 3 | 3 tasks | 1 files |
| Phase 14 P02 | 2 | 2 tasks | 2 files |
| Phase 14-public-edge-grafana-tls P03 | 12 | 2 tasks | 2 files |
| Phase 15-log-stack P01 | 35 | 3 tasks | 3 files |
| Phase 15-log-stack P03 | 20 | 2 tasks | 4 files |
| Phase 16-error-tracking-glitchtip P01 | 3m | 2 tasks | 2 files |
| Phase 16-error-tracking-glitchtip P02 | 6 | 2 tasks | 3 files |
| Phase 17 P01 | 5 | 3 tasks | 4 files |
**Per-Plan Metrics:**

| Plan           | Duration | Tasks   | Files   |
| -------------- | -------- | ------- | ------- |
| Phase 20 P01   | 7m       | 3 tasks | 3 files |
| Phase 20 P02   | 5        | 2 tasks | 2 files |
| Phase 20 P03   | 1m       | 2 tasks | 1 files |
| Phase 20 P07   | 0m       | 2 tasks | 2 files |
| Phase 20 P09   | 0m       | 2 tasks | 2 files |
| Phase 20 P04   | evidence | 2 tasks | 1 file  |
| Phase 20 P08   | 20m      | 1 task  | 4 files |
| Phase 20 P05   | cont.    | 2 tasks | 3 files |
| Phase 21 P01   | 13min    | 2 tasks | 5 files |
| Phase 21.1 P01 | 20m43s   | 3 tasks | 5 files |
| Phase 21.1 P02 | 29m      | 3 tasks | 7 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- [Phase 12-17 roadmap]: v3.0 ordering invariants — resource protection (swap + PriorityClass/QoS + ns/RBAC) FIRST; metrics before logs/errors; obs deploy pipeline lands with metrics (P13) so metrics can deploy without widening runtime CD; edge (DNS→HTTP vhost→certbot→TLS) sequenced inside the UI-exposing phase; NetworkPolicy LAST (P16) after scraping/datasources proven; SDK track (P17) after the GlitchTip DSN exists.
- [Phase 12-17 roadmap]: swap does NOT protect pods on k3s (NoSwap default + issue #12677) — pod OOM protection is PriorityClass/QoS, not swap; swap is host-process relief only.
- [Phase 13/14 split]: metrics validated INTERNALLY in P13 (port-forward / ClusterIP, no public edge); the public obs-edge (DNS → HTTP vhost → certbot → TLS) is its own P14 that puts Grafana online. EDGE-01/02/03 + MET-07 → P14. Both grafana. + errors. certs issued in one P14 obs-edge bootstrap run (Pitfall 9 rate-limit avoidance); GlitchTip (P16) reuses that edge by filling in its ClusterIP.

- CD first / cutover last is the only hard ordering; Phases 7-10 are independent and sequenced by capacity.
- Edge (7) and restore drill (8) must land before cutover (11): the cutover lever IS the nginx upstream and must be proven reversible, and production is never flipped without proven recoverability.
- kubectl-native CD replaces SSH/scp: WireGuard-in-CI → namespace-scoped ServiceAccount with a long-lived token Secret → `kubectl apply` against the closed k3s API.
- Namespace + CI RBAC are operator-bootstrapped once (a namespaced Role cannot create the cluster-scoped Namespace); CI never creates the namespace.
- Anti-features confirmed out of scope: ArgoCD/Flux, service mesh / canary, cert-manager/ingress, `mc`, full-tunnel WireGuard, PITR/WAL, `--insecure-skip-tls-verify`.
- [Phase ?]: Long-lived kubernetes.io/service-account-token Secret used for ci-deployer (not TokenRequest)
- [Phase ?]: 01-ci-rbac.yaml is operator-applied once; CI deploy glob (Plan 04) must exclude it
- [Phase ?]: Both SA token and WireGuard key rotate in the same maintenance window to prevent credential gap
- [Phase ?]: GitHub environment secrets updated before VPS rotation to prevent mid-window deploy failures
- [Phase ?]: D-4: no custom certbot timer; drop-in extends stock certbot.service (EDGE-02, 07-02)
- [Phase ?]: D-5: OnFailure= drop-in routes failures to certbot-renew-failure.service, logger -p user.crit (EDGE-03, 07-02)
- [Phase 07-03]: D-7: ufw 6443 only on wg0 interface — wg0 pre-check exits 1 with FATAL if interface absent (EDGE-04)
- [Phase 07-03]: D-8: backup live vhost to .bak before overwrite; teardown restores .bak exactly (EDGE-05)
- [Phase 07-04]: EDGE-01..05: all requirements documented in docs/edge-bootstrap.md runbook (offline/operator-only split, Phase 11 lever, reversibility proof)
- [Phase 08-02]: DRILL-04 machine-enforced in CI: depth-1 glob guard in validate_manifest_shape() blocks accidental drill manifest promotion to CD path
- [Phase ?]: Six-section operator runbook order: overview-policy-apply-probe-evidence-caveat
- [Phase ?]: Evidence table blank by design: operator gate for S3-03 proof before apply
- [Phase ?]: strict_failures: 0 checks coverage; value divergence from parser rewrite is expected and allowlisted
- [Phase ?]: checks script+runbook marker strings; file existence alone insufficient (T-11-08)
- [Phase ?]: Phase 12-01 validation harness
- [Phase ?]: Phase 12-01 validation harness
- [Phase ?]: obs-ci-deployer Role is namespace-scoped to monitoring and error-tracking only — no access to solid-stats-staging enforced by k8s RBAC namespace boundary
- [Phase ?]: globalDefault:false on both PriorityClasses — prevents retroactive re-prioritisation of unclassed pods (Pitfall 6)
- [Phase ?]: daemonsets added to obs-ci-deployer Role for Grafana Alloy (Phase 15)
- [Phase ?]: ASSUMED Guaranteed QoS values (postgres cpu 500m/1Gi, server-2 cpu 250m/512Mi); Plan 05 must confirm vs live kubectl top P95
- [Phase ?]: rbac.create=false: Prometheus ClusterRole deferred to 01-obs-rbac.yaml operator-applied bootstrap
- [Phase ?]: scrapeConfigs static_configs for all 4 targets: avoids kubernetes_sd ClusterRole on single-node cluster
- [Phase ?]: postgres-exporter DSN via config.datasourceSecret existingSecret (postgres-monitor-secret/dsn)
- [Phase ?]: admin.existingSecret key correction (chart v10.5.15 nested key, not top-level adminExistingSecret)
- [Phase ?]: fullnameOverride: grafana — stable Service name for port-forward in 13-06 validation
- [Phase ?]: 4 dashboard ConfigMaps as separate YAML documents (Pitfall 8: one-per-JSON avoids 1 MiB k8s object limit)
- [Phase 14]: SKIP_UFW defaults to 1 for obs-edge — ports 80/443 already open from Phase 07; no duplicate ufw rules
- [Phase 14]: HTTP-first vhost pattern (RESEARCH Pattern 2 Option A): temp HTTP vhost install, certbot certonly -d, then TLS vhost swap; branch on cert-lineage existence
- [Phase ?]: UPSTREAM_PLACEHOLDER token in grafana vhost upstream block — sed-substituted by bootstrap-obs-edge.sh; offline validator (14-03) asserts no hardcoded ClusterIP
- [Phase ?]: errors. vhost: return 503 only, no upstream block — avoids nginx reload failure when GlitchTip not yet deployed (RESEARCH Pitfall 7)
- [Phase ?]: Validator 4 check groups mirror validate-edge.py structure
- [Phase ?]: Loki SingleBinary: replication_factor 1 + chunksCache/resultsCache disabled to prevent OOM
- [Phase ?]: Corrected metric names: loki_boltdb_shipper_compactor_running + loki_write_sent_entries_total
- [Phase ?]: ClusterRole stripped from 70-loki.yaml via Python YAML doc-split (obs-ci-deployer namespace-scoped, same as Phase 13 Prometheus)
- [Phase ?]: GlitchTip postgres uid=70 requires PGDATA subdir to avoid PVC bind error
- [Phase ?]: DB-poll migrate gate (showmigrations) instead of kubectl wait — no extra RBAC on glitchtip SA (T-16-08, 16-02)
- [Phase ?]: validate-obs-manifests.py accepts error-tracking alongside monitoring (Pitfall 5, 16-02)
- [Phase ?]: RBAC gap: obs-ci-deployer in error-tracking needs batch/jobs verb before 16-04 — operator action (16-02)
- [Phase ?]: PLACEHOLDER tokens (NODE_IP_PLACEHOLDER, K8S_API_EGRESS_PLACEHOLDER) in netpol manifests for 17-03 NET-01 probe resolution
- [Phase ?]: Synthetic parity is non-production evidence; real parity remains operator-gated.
- [Phase ?]: Bundle validation binds source and collection evidence to pinned checksums.
- [Phase ?]: Source recall fixtures are deterministic and retain no query text.
- [Phase ?]: Frozen source is a private immutable snapshot, not the live palace.
- [Phase ?]: MemPalace v3.5.0 is the only migration oracle.
- [Phase ?]: Plan 20-08 approved lossless source metadata preservation and archive-wing routing; Plan 20-05 consumed it.
- [Phase ?]: Plan 20-05 retains the successful loopback Qdrant target for Plan 20-06 parity.
- [Phase ?]: The stable curator successor appends only mempalace_update_drawer to the exact ordered seven-tool predecessor.
- [Phase ?]: Curator validation remains offline and aggregate-only, using exact-ID complete-object comparison.
- [Phase ?]: The stale Phase 21 restore lock was retained durably before removing only its registered worktree.
- [Phase 21.1]: Fresh process-loaded client metadata is the client-policy authority. — Raw server enumeration cannot prove client-side exclusions.
- [Phase 21.1]: The approved live correction changed only the active drawer wing. — Complete canonical comparison and all control inventories passed.

### Pending Todos

- Phase 6 (RESOLVED 2026-06-13): live WireGuard handshake from a real GitHub runner
  - ci-deployer SA-token auth + real `kubectl apply`/`rollout` CONFIRMED. Cluster
  became reachable; operator bootstrapped `01-ci-rbac.yaml` + a dedicated CI WG peer
  (10.8.0.3, persisted in wg0.conf) + set staging-env secrets (WG_*/K8S_*/GHCR_*).
  PR #1 dry-run green; master deploy green (5 workloads rolled out). Found+fixed 6
  latent CD bugs: WG key via /dev/stdin not process-sub (sudo FD), handshake
  init (keepalive+prime), kernel route to tunnel IP, per-file `-f` for apply,
  kubeconfig `--embed-certs`, exclude `00-namespace.yaml` from CD glob. See
  `06-VERIFICATION.md` (Live CI Verification). Follow-up: doc-drift cleanup in
  docs/staging.md, README.md, AGENTS.md (CD_SSH_* / deploy-staging.sh references).

- Phase 7 (RESOLVED 2026-06-13): all 6 live-VPS UAT checks PASSED on
  root@89.223.124.200 (nginx -t, scoped certbot --dry-run, OnFailure drop-in, ufw
  6443-on-wg0, live curl TLS+HSTS+upstream, teardown→re-bootstrap reversibility).
  Edge adopted into repo-managed state. Found+fixed 2 live-only bugs: vhost drift
  (03521f5), ufw 6443/tcp→proto tcp (cfa2485). NOTE: unscoped `certbot renew
  --dry-run` hangs on operator-owned auth.solid-stats.ru cert (relay/auth vhost,
  outside Phase 7 scope) — Phase 7 cert renews cleanly when scoped by --cert-name.

- Phase 8 (RESOLVED 2026-06-13): live restore drill PASSED on the cluster
  (DRILL_RESULT=PASS, backup 20260612T030008Z, 26 tables/303267 rows restored to
  scratch solid_stats_drill; postgres-0 untouched; Job self-cleaned). Found+fixed
  2 live-only bugs: apk-needs-root → root initContainer + non-root main split
  (978e2f2); main uid 999→70 (real postgres user) for initdb getpwuid. See 08-UAT.md.

- Phase 10 (RESOLVED 2026-06-13): S3-03 empirically proven on live Timeweb S3 —
  GET returns standard 404 NoSuchLifecycleConfiguration; PUT→GET round-trip + a
  computed x-amz-expiration confirmed on an isolated test prefix; `delete-bucket-
  lifecycle` is a NO-OP (config is replace-only, never removable). 30-day retention
  APPLIED to backups/postgres/ via `FORCE_OVERWRITE=1 scripts/apply-s3-lifecycle.sh`
  after a backup-inventory review (37 backups; the 6 oldest >30d async-expire; 31
  retained, incl. today's). The `NoneType` aws-cli bug is a client parse error on the
  empty-<Message> 404; a latent v2.x follow-up: the apply guard/probe crash only on a
  CLEAN bucket (this bucket now always has a config, so non-blocking). See 10-UAT.md,
  docs/s3-lifecycle.md §5/§7.

- Phase 11 (mechanism LIVE-VERIFIED 2026-06-13; live flip DEFERRED BY SCOPE): the
  cutover MECHANISM was verified live without flipping prod (option B) — SELF_TEST ran
  the real rollback() (byte-restore asserted); DRY_RUN enforced both gates (fail-closed
  on missing green-diff, correct preview when satisfied via a /tmp gate); the live edge
  vhost is cutover-ready (`# CUTOVER:` marker + upstream server 10.43.94.103:3000;
  `nginx -t` successful). The actual production traffic flip (switch+reload+smoke +
  ~24h monitoring) is DEFERRED BY SCOPE (AGENTS.md: v2 = staging only; production
  cutover intentionally deferred) — a future production decision, not a v2 item.
  Turnkey: scripts/cutover.sh + docs/cutover.md. NOTE: green-diff gate is COVERAGE-only,
  never value-equality (new parser intentionally diverges from legacy).

### Blockers/Concerns

- Phase 6 (CD) — ✓ ALL RESOLVED 2026-06-13 (live CI): 51820/udp egress from a real runner works (handshake completed), the explicit SA token Secret + namespace-scoped RBAC authenticate and cover `rollout status`, and TLS to `10.8.0.1:6443` succeeds (serving-cert SAN OK — no TLS error on apply/rollout). Original concerns kept for history:
- Phase 6 (CD): WireGuard handshake from the ephemeral runner must be gated before any `kubectl`; 51820/udp outbound from GitHub-hosted runners is assumed and must be validated early.
- Phase 6 (CD): k8s ≥1.24 SA has no auto-token Secret — the `kubernetes.io/service-account-token` Secret must be created explicitly; serving cert must carry `10.8.0.1` in its SANs.
- Phase 6 (CD): RBAC must be namespace-scoped yet still cover `rollout status`; verify with `auth can-i --list` and an SA-impersonated dry-run.
- Phase 8 (DRILL): the drill must run in an ephemeral scratch PostgreSQL with a guarded target DB name — never live `postgres-0` / `postgres-data`.
- Phase 10 (S3) — ✓ RESOLVED 2026-06-13: Timeweb lifecycle parity proven via a live put-then-get round-trip + observed x-amz-expiration. NEW finding: `delete-bucket-lifecycle` is a NO-OP (replace-only); rollback = PUT a new config.

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
| --- | ------------- | ------ | -------- | ----------- |
| 260614-hvq | Fix obs CD: move empty namespaced Role+RoleBinding out of obs manifests into operator-bootstrap RBAC and forbid them in validator | 2026-06-14 | 36b03fc | [260614-hvq-fix-obs-cd-move-empty-namespaced-role-ro](./quick/260614-hvq-fix-obs-cd-move-empty-namespaced-role-ro/) |
| 260614-ij3 | Fix GlitchTip migrate/seed Jobs blocked by NetworkPolicy — add app.kubernetes.io/name=glitchtip pod-template labels so allow-glitchtip-db-egress selects them | 2026-06-14 | 08da0aa | [260614-ij3-fix-glitchtip-migrate-seed-jobs-blocked-](./quick/260614-ij3-fix-glitchtip-migrate-seed-jobs-blocked-/) |
| 260614-tvy | Migrate CD from WireGuard to SSH tunnel for k3s access (Timeweb blocks inbound UDP at the hypervisor — WG dead; TCP/SSH works). New ssh-tunnel-up.sh + kubeconfig 127.0.0.1:16443 with tls-server-name; both workflows swap WG→SSH. wg-tunnel-up.sh + WG secrets initially retained (later fully removed in 260614-ulu) | 2026-06-14 | 1bade73 | [260614-tvy-migrate-cd-from-wireguard-to-ssh-tunnel-](./quick/260614-tvy-migrate-cd-from-wireguard-to-ssh-tunnel-/) |
| 260614-ulu | Remove all WireGuard remnants from the repo (WG fully decommissioned — server+local interfaces, GitHub WG_* secrets, VPS ufw rules all torn down out-of-band). Deleted wg-tunnel-up.sh; reworked bootstrap-edge.sh + validate-edge.py + teardown-edge.sh (6443 private behind the SSH forward under ufw default-deny, no wg0 rule); swept README/AGENTS/6 docs + 5 script comments; renamed docs/wireguard-access.md→k3s-api-access.md. Zero WG refs outside .planning | 2026-06-14 | d7a4858 | [260614-ulu-remove-wireguard-remnants-from-repo-cd-r](./quick/260614-ulu-remove-wireguard-remnants-from-repo-cd-r/) |
| 260617-024 | Split replays-fetcher into a continuous page-1 **watch Deployment** (52-replays-fetcher-watch.yaml, args watch, node-exec heartbeat liveness) + a nightly full **run-once CronJob** (50-..., 08:00 Europe/Moscow, suspend off); both pinned to the watch-daemon image 9f091bf | 2026-06-17 | 04ed606 | [260617-024-split-replays-fetcher-into-watch-deploym](./quick/260617-024-split-replays-fetcher-into-watch-deploym/) |
| 6 | Correct stale milestone plan counter in ROADMAP.md | 2026-08-20 | b41619c | — |
| 261206-hbz | Govern SolidStats memory writes and links | 2026-12-06 | 84a4a54 | [261206-hbz-solidstats-memory-governance-and-drawer-](./quick/261206-hbz-solidstats-memory-governance-and-drawer-/) |

### Roadmap Evolution

- Phase 21.1 inserted after Phase 21: Curator Update Surface (URGENT)

## Deferred Items

Items now in scope for v2.0 (previously deferred at v1 close):

| Category | Item | Status | Deferred At |
| ---------- | ------ | -------- | ------------- |
| CD | kubectl-native CD over WireGuard | In scope — Phase 6 | — |
| Edge | Host nginx/certificate/firewall automation | In scope — Phase 7 | v1 planning |
| Restore | Automated restore drill validation | In scope — Phase 8 | v1 planning |
| App | `web` runtime wiring | In scope — Phase 9 | v1 planning |
| Storage | S3 lifecycle and retention policy enforcement | In scope — Phase 10 | v1 planning |
| Production | Production traffic cutover | In scope — Phase 11 | v1 planning |
| S3 | Distinct replay/artifact retention windows (S3-04) | Deferred to v2.x | v2.0 scoping |
| CD | PR dry-run diff comment (CD-10) | Deferred to v2.x | v2.0 scoping |
| DRILL | Scheduled restore-drill CronJob + alerting (DRILL-05) | Deferred to v2.x | v2.0 scoping |
| CUT | Weighted / blue-green nginx cutover (CUT-05) | Deferred to v2.x | v2.0 scoping |
| Docs | Phase 6 doc-drift: drop `CD_SSH_*` + `scripts/deploy-staging.sh` refs from docs/staging.md, README.md, AGENTS.md; document the new WG_*/K8S_* secrets | Deferred to v2.x | v2.0 close (2026-06-13) |
| S3 | `apply-s3-lifecycle.sh` GET-before-PUT guard + probe-Job heuristic crash on a CLEAN bucket (aws-cli v2.32.7 `NoneType` bug on the empty-`<Message>` 404) — classify from the raw `<Code>`/HTTP status so a fresh-bucket first apply works | Deferred to v2.x | v2.0 close (2026-06-13) |

## Session Continuity

Last session: 2026-08-24T20:32:37.079Z
Stopped at: Completed 21.1-02-PLAN.md
Resume file: None

## Operator Next Steps

- Stop at the verified Phase 21 boundary per explicit user direction.

- Phase 22 remains planned but not started. Resume only when the user explicitly
  requests archive-distillation planning or execution.
