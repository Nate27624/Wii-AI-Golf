# V3 metadata latency study — 2026-12-05

Scope: V3-P2-LATENCY, proposal only; no production state changes, held source edits, local requests, or lease-policy changes. Server baseline [62170992](https://github.com/Nate27624/Wii-AI-Golf/tree/62170992ffa18ee7fd640fc3a2216ad971a68b1e).

## Observed timing

Sanitized results from private LocalOps Actions runs 47578079359 and 47578187767 (immutable run/job records; accessible to the operator). These are individual observations, not statistical estimates or proof of five-worker reliability.

| Operation | Host elapsed | Remote seconds | Remote calls | Cache hits |
| --- | ---: | ---: | ---: | ---: |
| Cloud acquire, success | 52.12 s | 52.05 s | 220 | 86 |
| Cloud manager pass, success | 72.46 s | 72.39 s | 284 | 94 |

Both have only 0.07 s measured non-remote time. Mean remote time per call is about 237 and 255 ms respectively; remote waiting is over 99.8% of the measured request processing. Manager pass is not plain renewal. Historical successful pre-cloud renewal receipts 156 and 158 took 80 and 71 seconds from issue creation to receipt comment, respectively; these are end-to-end timestamps, not equivalent to host elapsed time. No verified cloud plain-renew timing is established here.

This worker's successful cloud acquire: issue creation 22:43:16 UTC, state clock 22:44:12 UTC, issue closed 22:44:44 UTC. Thus 56 s to committed acquisition clock and 88 s to closure; the receipt arrived between those points. The lease expires 120 s after the broker acquisition clock, not after receipt publication. Closure consumed 32 s of its lifetime. Concurrent fresh sessions triggered replacement of pending workflow runs, but durable pending issues remained available to the active drain. No conclusion about all five outcomes is warranted.

## Budget and bottleneck

A 120 s request admission window must cover Actions startup, queue wait, journal reservation and broker admission. A separate 120 s inactivity window must cover receipt delivery, worker work and renewal processing. At 52 s serial full-service time, five acquisitions alone imply roughly 260 s processing, before runner startup or other operations. This is an illustrative bound based on equal service times, not a measurement of the batch. A renewal behind even two such requests can miss expiry; enqueue time is not heartbeat time. A worker must not interpret a historical receipt as current authority.

The cloud host measures remote calls and elapsed time but not individual stage totals. Its private journal synchronously writes the binding before dispatch and the receipt before delivery. Each snapshot checks privacy, reads the live ref, constructs a blob/tree/commit, reads back and verifies the candidate, advances the ref non-forced, then verifies the live ref. The broker separately reads and validates the hot state and authorization against the current dispatch epoch, validates the transition and advances the canonical state with CAS. Per-write repository privacy checks, repeated live ref reads, immutable-object verification, and receipt delivery contribute to the call count. Attribution of time among these stages is not measured. LocalOps reviewed transport and cloud changes: private PRs 163 and 165; source paths src/v3_cloud_host.py, src/v3_mailbox_host.py and server orchestration/github_store.py.

## Proposed sequence (requires separate scoped implementation)

1. Add sanitized per-stage counters and monotonic durations for admission/journal reserve, hot-state reads, authorization, candidate construction, CAS, receipt snapshot and delivery. Record creation-to-admission and committed lease-to-receipt delay, with operation and terminal result only; no payloads, IDs from research data, tokens, or raw logs. Capture p50/p95/max on successful and failed requests, separate cold and warm runs.
2. Examine immutable Git object read amplification: retain exact SHA/content verification and bounded defensive-copy cache across the serialized drain, including journal candidate read-back. Do not cache refs, privacy responses, issue snapshots, time, authorization or write results. Instrument cache misses before adjusting capacity. This is an incremental optimization, not an assumption that the existing cache is ineffective.
3. Investigate a reviewed compact append-only journal or transactional durable service to remove whole-SQLite snapshot rewrite overhead as history grows. Preserve durable reservation before mutation, durable receipt before comment, immutable request binding, original epoch, uncertain receipt-only replay, exact state CAS, privacy and fail-closed restart. Do not replace or reset the production journal as part of this study. A batching proposal is unacceptable if it allows dispatch before its individual reservation is durable.
4. If service time remains above budget, propose an operator-approved independent transport/transaction architecture or lease-policy review; do not extend leases or relax freshness checks silently. Prioritize measured scheduling and transport latency over micro-optimizing Python.

Proposed performance acceptance (not current observed SLA): cold issue-to-admission p95 <= 20 s; committed transition-to-receipt p95 <= 10 s; five genuine concurrent acquires admitted inside 120 s with unique fences and no expired claims at receipt. Plain renewal p95 <= 20 s end-to-end with a documented safety margin. Measure a mixed workload including an overdue manager pass and renewal under contention. Compare baseline and candidate at the exact deployed revisions, and record uncertainty rather than manufacturing timing evidence. A serial budget of 5 x 20 s leaves only 20 s for all startup/queue overhead; verify actual batch behavior.

## Required offline controls

Use synthetic transport and a deterministic clock; count per-stage calls without changing operation semantics. Test cached immutable reads versus uncached reference/privacy/time checks, corrupted object and journal snapshots, concurrent ref CAS loss, revoked visibility, epoch transition during mutation, expired fence, runner restart after reservation/before mutation and after mutation/before receipt, failed comment/close, duplicate delivery and changed body. Verify no extra mutation on ambiguous response and no credential or private payload in timing instrumentation. Run focused broker, store, ingress and cloud tests and full Windows/Linux CI at exact implementation heads. Test five requests with artificial 20/50/70 s service times, delayed startup and heartbeat under contention; distinguish synthetic queue simulation from live acceptance.

No tests or production changes are claimed for this documentation proposal. No private mailbox bodies or receipt tokens are published. Current bottleneck is confirmed remote latency; stage-level attribution and current cloud renewal timing remain open.
