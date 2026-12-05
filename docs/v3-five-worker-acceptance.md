# V3 five-worker production acceptance

## Scope and evidence levels

This is a metadata-only protocol for the approved Wii Golf V3 dispatch, not a new dispatch authority or permission for live game activity. The private Work Queue and authenticated broker receipts are authoritative. The operator starts genuinely separate chats; one chat must never fabricate additional workers. The shared trusted GitHub account does not establish independent authenticated security principals.

Separate four gates: (A) concurrent admission, (B) sustained concurrent ownership and renewal, (C) canonical allocation and recovery, and (D) cleanup. Offline regression tests can establish expected behavior, not live acceptance. A single successful acquisition or workflow is insufficient.

## Preflight and admission

1. Record operator authorization, production dispatch epoch, goal pin, state ref/head, queue revision and trusted observation time. Verify no pause, unresolved publication intent or unauthorized historical hold transfer. Do not alter goals, reservations or scope merely to manufacture capacity.
2. The manager uses a fenced manager pass to provide at least five eligible independent tasks (count the manager separately when applicable). Confirm completed dependencies, nonoverlapping paths/resources, and enough remaining lease time for the experiment. Record legitimate idle capacity if fewer tasks exist; do not create dummy tasks or synthetic live sessions.
3. Operator opens five or more separate chats using the same current entry instruction. Each reads the private main entry contract, generates its own session, submits exactly one acquire, and preserves the issue ID. A delayed or lost response is reconciled against that exact issue; no speculative second acquire.
4. Each worker validates numeric receipt actor, immutable issue ID, exact UTF-8 body SHA-256, session, schema, broker status, epoch, assignment and scope. Missing context requires the prescribed same-session context recovery. Match the returned task/run/fence to current authoritative state and verify the actual expiry against trusted current time before work.

## Measurement and acceptance checklist

Keep the detailed evidence privately: issue and comment IDs, request/body digest, session and operation identities, committed state heads and revisions, role/task/run/fence, dependency/hold checks, assignment completeness, observed timestamps, acquisition/expiry/heartbeat, actual request and receipt times, and final disposition. Publish only sanitized aggregates. Use one immutable common state snapshot for the concurrency assertion; independently verify effective expiry and pairwise distinct active tasks/runs/sessions and exclusive paths/resources. A stale IN_PROGRESS row is not an active lease.

- A PASS requires at least five independent worker sessions with valid overlapping active lease intervals and correct assignments at one common observation. If manager is counted, explicitly report manager plus workers; prefer five workers plus manager. All admitted requests must have an authenticated terminal disposition.
- B PASS requires each admitted worker to make at least one successful fenced renewal while the cohort is active, with its exact run/fence and a durable checkpoint; prove renewal before the prior effective expiry and verify updated authoritative deadlines. Record maximum and median latency, queue dwell, broker commit time and receipt delivery separately where available. Suggested operating objective: initiate renewal with at least 180 seconds left under the 300-second lease model, and stop substantive work if remaining time cannot safely cover commit/verification. A 120-second historical lease retains its actual recorded deadline. Do not infer p95 from a tiny sample.
- C PASS requires an authorized manager pass adding an isolated task, a different eligible session acquiring it and receiving its objective/scope/checkpoint, and exact context recovery after a reviewed runner restart or a real observed restart. Record recovery head/revision and checkpoint equality. Verify blocked dependencies and stale fences fail closed using approved offline controls unless explicitly authorized for a bounded production test. Record any live negative case separately.
- D PASS requires every test run to finish or release via its exact current fence, or be explicitly reconciled as expired. Confirm no orphan active runs attributable to this cohort, no duplicate uncertain submissions, no unresolved receipt delivery, no accidental hold change, and no unreviewed source publication. Preserve all historical evidence. A completed issue is not evidence of a completed task.

## Contention and failure criteria

Serial state mutation is expected; simultaneous ownership is not the same as simultaneous writes. Report how many requests were admitted, pending, rejected, idle, expired, replayed or lost; count only verified live leases. A cancelled workflow is not a failed request if a later authorized drain processes the same issue. If an eligible task remains unclaimed, receipts are absent, scopes collide, renewal expires, or the broker cannot establish its state, mark the relevant gate blocked or failed, preserve the exact pending IDs, stop writes and reconcile. Do not bypass the production mailbox, create replacement identities or treat a workflow retry as a new operation.

## Initial production observation — 2026-12-05

Six independent session requests were observed, with six distinct authenticated successful acquisition receipts, included assignments, and matching run/fence records in one common committed queue snapshot (revision 45, epoch 1). Five workers and one manager were active simultaneously; worker documentation scopes were distinct. The six issue-create-to-close times in seconds were 35, 39, 50, 65, 77, 87 (median 57.5, maximum 87); closure latency is an upper-bound proxy for receipt visibility, not broker service time. All six request digests matched exact request bodies. The detailed receipt references and state evidence remain in the private mailbox.

This establishes gate A for the observed cohort only. Renewal, manager-created task acquisition, restart recovery, negative controls and cleanup require separate verification; no overall production acceptance or independent-principal isolation is claimed. No live game operations or private data publication were performed.
