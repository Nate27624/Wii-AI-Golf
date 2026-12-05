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

## Follow-up: actual six-session concurrent acceptance sample

The preceding measurements are historical, not the current transport baseline. In the later reviewed cloud deployment, the Git batch adapter and separate bounded receipt publication reduced REST object traffic while retaining serial canonical mutations. A successful real six-acquisition drain (private immutable Actions run 47584597633, job 145876575670) produced these sanitized aggregate observations; the six request issue creation and closure timestamps were independently read. The broker returned 200 for each. At a subsequent authoritative snapshot six distinct task/run/fence combinations were simultaneously in progress and unexpired. This demonstrates actual overlapping ownership, not simultaneous writes or full restart acceptance.

| Metric | Six-acquisition sample |
| --- | --- |
| Issue creation to closure, seconds (in service order) | 35, 39, 50, 65, 77, 87 |
| Preparation, seconds | 19.52, 14.65, 14.38, 14.87, 14.07, 14.47 |
| Remote waiting, seconds | 11.32, 9.66, 9.82, 9.96, 9.60, 9.89 |
| Remote calls per prepare | 52, 51, 51, 51, 51, 51 |
| Receipt delivery, seconds | 2.25, 2.51, 2.24, 3.44, 2.36, 2.37 |

Mean preparation 15.33 s; remote waiting 10.04 s (65.5% of aggregate preparation), leaving 5.29 s per request outside the remote timer. Mean receipt delivery 2.53 s; maximum observed closure latency 87 s. Closure and receipt publication are distinct endpoints; the job log includes both. Compared with the earlier single acquire of 52.12 s and 220 remote calls, preparation in the new sample is approximately 71% faster and mean call count approximately 77% lower; these are cross-run descriptive comparisons, not controlled causal estimates. Five warm requests each used 51 calls; the logged cache-hit counter was zero throughout. This does not prove the local Git object store had no reuse.

A subsequent plain renewal succeeded with the same fence and durable checkpoint in 30 s creation-to-closure. Current managed leases use a 300 s inactivity duration (not the historical 120 s); the 120 s request admission freshness limit is separate. Actual receipt and current authoritative state govern expiry. Renewal latency is still not a distribution and six acquires are not a p95 benchmark.

### Updated performance budget and next implementation candidates

The observed serial prepare sum was 91.96 s for six requests; delivery overlapped prepare. For six fresh acquisitions arriving together, target first-runner startup <= 15 s and mean prepare <= 10 s with a <= 5 s final delivery allowance, giving an illustrative 80 s end-to-end budget. Reserve 40 s beneath the 120 s admission limit for variance, retries and urgent work; admission happens before delivery. Target renewal <= 30 s p95 under mixed load and request renewal at least 90 s before the verified lease deadline; the latter is a proposed worker margin, not a changed lease rule. Verify on repeated controlled mixed-load runs, not extrapolation from this one sample.

Prioritize profiling the remaining 51 remote calls and 5.29 s outside the remote timer. Add stage-specific counters for fresh issue listing, privacy/ref checks, durable binding/receipt snapshots, Git hydrate and local object operations, exact-parent publication, assignment construction and delivery. First optimize duplicated immutable object fetches and local process startup; preserve live ref, visibility, clock and identity checks and durable binding/receipt ordering. Retain one serialized canonical mutation lane and bounded independent receipt publishers. Do not parallelize blind CAS mutations or cache mutable authority. Independently measure runner admission and scheduler rescan overhead; any coalescing must still discover renewals and recover every durable pending request after cancellation. Separate proposal from deployment; no production change is authorized by this document.

Offline acceptance additions: fake-clock six-acquire burst with a renewal arriving between acquisitions; verify urgent priority, bounded normal admission, no duplicate effects, exact run/fence expiry and checkpoint; inject cancelled pending runner, lost push response and failed delivery while another receipt publishes. Assert one mutation per request, fresh authoritative reads, exact-parent CAS, restart recovery and unchanged receipt identity. Count calls by stage and compare identical synthetic workload with/without candidate optimization. Reject any speed gain that loses authority checks or changes results. These tests are proposed, not executed in this documentation-only study.

Remaining gaps: repeated live mixed-load p95, exact-stage attribution, restart acceptance, and exact-head PR CI. No private request bodies, credentials or live game actions are included.
