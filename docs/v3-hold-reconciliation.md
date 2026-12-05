# Historical reservation reconciliation — review proposal

Source baseline: [62170992](https://github.com/Nate27624/Wii-AI-Golf/tree/62170992ffa18ee7fd640fc3a2216ad971a68b1e). Canonical migration discussion: #485. This is a source-only review, not an activation plan, authorization, or live queue update. It contains no private mailbox payloads, session tokens, local paths, or capture data.

## Proposed dispositions

All 22 historical reservations should remain **RETAIN** for now. A potential future transfer is explicitly conditional, not an instruction to apply it. Closed source work is not evidence that a local effect or historical reservation has been settled. The identifiers below are human-readable historical workstreams, not a serialization of the private queue.

| Historical workstream | Public provenance | Disposition and condition |
| --- | --- | --- |
| S000 dispatcher pause | #320; #485 | RETAIN; operator pause; no dispatcher restart. |
| S000 memory integration | #121; #415; #485 | RETAIN; reconcile integration dependencies and unfinished effects before rescoping. |
| S001 corrected A-motion capture | #390 | RETAIN; private/live capture and authorization unresolved. |
| S001 blind A-state experiment | #390 | RETAIN; preserve independent controls and capture authorization. |
| S002 A-motion component retrospective | #121 | RETAIN; reconcile private evidence and historical outputs. |
| S002 accepted power to launch | #418; draft #484 | RETAIN now; candidate TRANSFER only after independent review of existing draft, exact scope and effects. |
| S002 Ball/KCL coordinate provenance | merged #477 (4100e549) | RETAIN; completed offline validator; native coordinate basis and units still unknown. |
| S002 guest-step evidence | merged #476 (90d59cc3) | RETAIN; guest step count not established by offline tests. |
| S002 read-only inspector | #392 | RETAIN; reconcile overlapping inspector drafts and separately authorized private/live effects. |
| S002 selected Ball v0 provenance | #415; draft #483 | RETAIN now; candidate TRANSFER only after draft and historical #455 evidence reconciliation. |
| S003 airborne integration | merged #475 (ef480b48) | RETAIN; zero-wind candidate is not native parity. |
| S003 CCD face first-entry hotfix | merged #482 (501361a9) | RETAIN; completed synthetic fix, preserve other CCD defect scope. |
| S003 CCD precision oracle | merged #478 (9848a3be) | RETAIN; independent synthetic reference, no native KCol promotion. |
| S003 swing-power discrimination | #4; #418 | RETAIN; accepted native power and private/live permissions unresolved. |
| S003 terrain lie scalars | #415 | RETAIN; do not infer native scalar meaning. |
| S003 M2 reference bounds / alias | merged #481 (b7abeeba) | RETAIN; completed bounded synthetic oracle, native parity unknown. |
| S004 operator pause | #5 | RETAIN; training gate remains closed. |
| S005 operator pause | #6 | RETAIN; censored outcome is not measured carry. |
| V3 cutover integration | merged #493 (ab35bb31) | RETAIN; no worker edits to shared broker/state or change of production mode. |
| V3 lease core | merged #490 (838c3699) | RETAIN; no independent changes to broker/store/ledger contracts. |
| V3 shadow import | #489 closed without merge; #490 merged | RETAIN; source exists on baseline; establish exact stacked ancestry before considering disposition. |
| V3 knowledge | #492 merged (458785e2) | RETAIN; onboarding changes require a separately assigned nonoverlapping scope. |

## Verified source and review limits

GitHub pull-request metadata confirms the merges named above. #483 and #484 remain open drafts, and their respective proposed audit scripts are absent on the pinned baseline. The baseline contains the shadow import, cutover, airborne, first-contact and parity-oracle modules. The exact ancestry of #489's changes and every historical file/CI result were not independently revalidated; source presence does not establish equivalence, acceptance, or private execution. No private archive, local runner, historical mailbox or live game was accessed.

For the two candidate transfers, verify current main, exact path equality, open PR file manifests, reviewed dependency closure, prior action/approval/result identity, unresolved or uncertain effects, source provenance and fresh owner eligibility. Maintain fail-closed abstention; the drafts are not merge-ready. A historical pause remains a pause unless the operator explicitly changes it.

## Atomic reconciliation boundary

At the pinned source, `state.activate_shadow` requires a complete disposition map, permits only RETAIN or TRANSFER, and transfers only an exactly matching historical hold to a BLOCKED task opened by the same plan. Dependencies must already be CLOSED; overlap and unmatched transfers reject. `state.propose_cutover` allows a plan only for activation and checks its digest against the trusted observation manifest and operator approval. An ordinary manager pass is not an arbitrary hold-release operation. No RELEASE action exists in this contract.

For an already-active system, this is a gap, not a reason to roll back or repeat activation. Keep all reservations until an operator-approved, reviewed active-state reconciliation transition is available. The manager should propose a bounded change with complete hold disposition, immutable reconciliation evidence, explicit effect settlement, current revision CAS, current goal/phase and owner checks, and atomic transfer plus history recording. Never edit the durable ref directly or reuse a stale activation approval. Completed work can remain retained; any future release semantics require a separate approved implementation and proof that no unreviewed effect or overlapping scope is exposed.

Required offline negative cases: missing disposition, unknown hold, nonmatching paths/resources, stale revision or fence, wrong dispatch epoch/goal, unclosed dependency, unresolved effect, competing task or hold, parked/closed task transfer, unauthorized release, lost response and duplicate request. Positive case: exact independently authorized transfer updates reservation, task status and history once, with all other reservations and goals preserved. Use synthetic state only; no production experiments.

**Review outcome:** all 22 RETAIN; zero transfers or releases authorized. Candidate sequencing: resolve the two draft audits and effect/overlap reviews before considering new allocations; obtain reviewed active-state reconciliation capability before any hold mutation. No live research or training permission follows from this document.
