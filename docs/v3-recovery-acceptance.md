# V3 recovery acceptance — S005

Scope: documentation only; no host changes, live requests, local execution, journal reset, or held-path mutation. Public model baseline `62170992ffa18ee7fd640fc3a2216ad971a68b1e`. Transport source reviewed separately; no private mailbox records or credentials are published. This is a test design/source review, not executed acceptance.

## Existing evidence and gaps

The model has explicit expiry, durable checkpoint, stale-worker and lost-ref-response tests. The cloud transport separates durable admission/receipt persistence from delivery and checks the issue identity before posting. Uncertain persistence poisons the current journal instance; normal restart loads rather than initializes the journal. Renewal priority does not guarantee a timely lease: a currently executing serialized commit or a slow delivery can still consume the remaining lease budget. Current managed V3 acquisitions and renewals use a 300-second inactivity deadline; historical 120-second leases retain their recorded expiry until a valid renewal. Never compute authority from a nominal duration or receipt arrival time: use the committed run, fence, heartbeat and actual expiry, checked against trusted current time. A success receipt can describe a historical operation, not current ownership. Treat current context and trusted expiry as distinct from receipt delivery.

## Failure-injection matrix (offline only)

Use synthetic actors, a disposable local Git repository or fake REST transport, temporary journals, a deterministic clock, and counted mutations. Never use a production ref or token. Inject a one-shot failure before and after each indicated transition; restart with the same persisted journal and original request identity. Record state revision, fence, operation count, receipt count and task checkpoint, not private body content.

| Injection | Required outcome |
|---|---|
| Crash before admission is durable | No broker mutation; original immutable request may be evaluated once. |
| Crash after reservation, before broker response | Reconcile original identity; unknown does not authorize a new mutation. |
| Broker ref commit succeeds but response is lost | Read back authoritative state; one effect maximum; original receipt or explicit uncertain outcome. |
| Journal ref write response lost | Stop poisoned instance; reload actual head; never reset or overwrite journal. |
| Receipt persisted, runner dies before comment | Redeliver the same authenticated receipt; no second broker mutation. |
| Comment POST succeeds but response lost; close fails | Detect matching authenticated receipt on restart; close without a second effect. |
| Body edited, wrong actor/epoch/fence or forged receipt | Reject; no mutation, no false success. |
| Lease boundary under both historical and managed policies | Exercise immediately before, exactly at, and immediately after the recorded deadline; renewal must not revive an expired fence. Verify a valid managed renewal uses the current policy while an untouched historical lease retains its original expiry. |
| Lease expires during delayed delivery | Reopen unfinished task, preserve checkpoint; stale finish/renew rejected; no automatic DONE. |
| Old worker resumes after successor acquired | Only successor fence may checkpoint/finish; historical receipt cannot restore authority. |
| Concurrent renew and acquire while delivery stalls | Independent task progress where eligible; serialized commit safety; measure deadline misses; never extend expiry implicitly. |
| Checkpoint or finish committed, response lost | Reconcile exact operation; successor sees last committed checkpoint, not an uncommitted draft. |
| Missing/corrupt journal or changed authority | Fail closed; no initialization on normal recovery, no V2 fallback. |

## Reproducible existing offline baseline

From the pinned public checkout, run:

```text
python -m unittest discover -s tests -p test_v3_orchestration_state.py -v
python -m unittest discover -s tests -p test_v3_work_queue_broker.py -v
python -m unittest discover -s tests -p test_v3_github_store.py -v
python -m unittest discover -s tests -v
```

Existing cases include `test_checkpoint_survives_timeout`, `test_expiry_at_boundary_and_run_reuse`, `test_expired_worker_cannot_finish_and_sweeper_reopens`, `test_lost_ref_response_and_no_blind_replay`, and `test_lost_response_replay_is_pinned_and_does_not_regrant`. The transport owner should additionally run its pinned cloud journal, worker host, scheduler and Git batching integration suites in credential-free fixtures. Those tests are not evidence of live availability.

## Acceptance boundary

The additional crash-window matrix is proposed, not yet executed. Require exact-head focused and full CI on configured platforms; record actual assertions, failure point, counts and elapsed times. Separate correctness from liveness: a fail-closed uncertain request is safe but not completed. Measure request-to-commit and commit-to-receipt separately; use trusted broker time for remaining lease budget. For a renewal receipt that reports only operation and revision, reconcile the exact committed state and current effective run before treating the renewal as usable. A successful receipt arriving after the effective deadline is not sufficient. Report unresolved requests as uncertain; do not discard, replay with new identity, stop the host, or relax fences. Manager/transport owners retain implementation scope. No migration-completion or live recovery claim follows from this document alone.
