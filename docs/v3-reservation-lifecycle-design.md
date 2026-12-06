# V3 reservation lifecycle: same-task continuation proposal

Status: offline design only. No production model, broker, dispatch phase, goal, historical hold or permission is changed by this proposal.

## Reproduced limitation

The managed V3 model's manager_pass checks additions against every canonical task row, including CLOSED and BLOCKED rows. This is deliberately conservative but prevents a follow-up from reserving the exact same files. Retiring OPEN work only parks it; it does not release its reservation. An expired run reopens unfinished work, not completed work. Changing names or path casing is not a valid workaround.

The existing host-only propose_hold_transfer is a different mechanism: it requires an exact BLOCKED task and its matching historical hold, settled effects, drained admission and independently authorized CAS publication. It cannot reopen a CLOSED task, and must not be generalized by dropping its historical-hold checks.

## Minimal first increment: preserve task identity

Prefer continuing the same canonical task instead of inventing a new row or releasing scope. Limit the first implementation to CLOSED or BLOCKED specialists with no active run, no reverse dependency edges, all prerequisites CLOSED, no overlapping historical hold or other task reservation. Preserve task key, paths, resources, role, priority, dependencies, thread, monotonically increasing fence, archive floor and all historical receipts. No manager reopening, PARKED reopening, scope transfer, dependency rewrite or goal change.

Reverse dependencies matter even if a dependent is already CLOSED: a completion currently identifies the task, not an immutable completion generation. Reopening it would change the meaning of that dependency. A later versioned-dependency design is required for such tasks. Do not weaken active-dependency validation or claim a closed dependent still proves acceptance of a new objective.

## Proposed transition

1. Pause fresh admissions and drain current leases and in-flight effects. Reconcile uncertain requests by their original identity. A negative lookup, timeout, administrative closure or elapsed time is not proof of settled effects. Require explicit independent host attestation of settled effects, no pending publication, and authorization of the exact proposal.
2. Bind the repository identity, state ref, exact current head, revision, dispatch epoch, goal SHA, prior task row (including checkpoint and fence), prior archive/index roots and reconciliation evidence digest to a canonical reviewed plan. The trusted host, not a worker or issue payload, supplies these attestations and verifies current head/clock. This is a separate maintenance operation, not a manager_pass field or a new ordinary worker action.
3. Recompute a pure proposal from the verified snapshot. Change only that row's status to OPEN, objective, acceptance and checkpoint, plus normal clock/revision/oversight epoch updates. Preserve all runs, terminal receipts, archive floors, goal, dispatch and holds. Validate exact scope equality and absence of conflicts again. Require no active runs in the initial conservative version; never sweep live ownership silently inside this maintenance operation.
4. Publish by nonforced CAS with the exact prior head and operation identity. Archive the entire prior task row, plan digest, authorization/evidence references, new row digest and resulting head/revision in immutable maintenance audit history atomically with the state. A changed head rejects; it does not authorize recomputation of a different plan. Recover an uncertain publication by the exact original operation and verified receipt; do not issue another operation until committed or definitively fenced noncommit. A matching committed replay is read-only; conflicting reuse rejects.
5. Resume ordinary admission only after independent verification of committed state, unchanged archive roots/holds and audit receipt. A new broker acquisition increments the existing fence. Old run IDs remain consumed; stale renew/finish cannot alter the new run. An exact historical terminal replay may return its original receipt, but cannot become a new completion or ownership grant.

This does not approve opening any historical reservation. Transfer to another task key or changing file scope requires a separate reviewed design with an atomic reservation lineage and dependency generation model, no release gap, no fence reset, exact effect reconciliation and auditable provenance. The existing one-hold transfer remains separate.

## Interaction with backlog replenishment

Continuation solves reservation reuse, not the manager eligibility trigger. The deployed manager_due observes the oversight epoch and review interval. Consuming the last OPEN task through acquisition does not itself change the oversight epoch. A reviewed queue can therefore have zero eligible specialists and idle sessions until a finish, expiry or periodic review. Simply making manager_due true whenever the queue is small creates a manager reacquisition loop after a review that finds no legitimate new work.

A separate low-watermark design should distinguish eligible ready work from active leases, blocked dependencies, held scopes and terminal rows. Use the configured cohort target and a bounded ready reserve only as planning inputs, not unconditional task quotas. A candidate trigger is an eligible-ready count crossing below a reviewed threshold, or a changed meaningful eligibility fingerprint since the last no-progress review. Record the reviewed fingerprint and explicit blocker disposition atomically with manager release. Repeated idle/acquire attempts and clock-only or receipt-only revision changes must not reset suppression; otherwise unchanged scarcity becomes an endless manager loop. A genuinely changed eligibility set, operator-approved goal/scope revision, settled-effect evidence, or normal periodic review may permit reconsideration. The existing changed-oversight trigger remains independent; any proposed extra trigger must retain the singleton manager fence, specialist progress without a manager, exact-revision CAS and fail-closed admission.

The precise state representation, threshold policy, authenticated evidence inputs and race/replay behavior require a separate offline model proposal and executable regressions. No manager eligibility change is implemented in this reservation lifecycle proposal.

## Executable specification and limits

The test file tests current manager_pass denial and existing hold-transfer denial on actual managed V3 state. Its explicitly test-only candidate transition uses actual validation, commit, archive projection and lease operations to check a conservative continuation contract: immutable scope, preserved history and holds, increasing fence, old run rejection, changed snapshot/plan rejection, unknown effects/authority denial, reverse dependency and live run denial, hold conflicts and nonterminal/manager rejection.

The oracle's boolean host attestations are synthetic inputs, not authentication. No production persistence, real authorization, CAS, immutable audit publishing, recovery receipt routing, operator controls or dependency versioning is implemented. Passing these tests establishes only model-level feasibility. Production implementation requires separately assigned and reviewed model/store/broker/host integration, durable CAS audit/replay tests on disposable refs, negative authorization tests, privacy/compatibility checks, exact-head Windows/Linux CI and separately authorized deployment. Until then, the existing reservation denial remains authoritative.

Rollback: discard this proposal/test-only branch. No persisted format or runtime changes.
