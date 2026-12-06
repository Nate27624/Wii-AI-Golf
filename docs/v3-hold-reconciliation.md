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
| V3 shadow import | #489 closed as constituent of merged #490 | RETAIN; exact #489 head is an ancestor of current main; historical holds remain in force. |
| V3 knowledge | #492 merged (458785e2) | RETAIN; onboarding changes require a separately assigned nonoverlapping scope. |

## Verified source and review limits

GitHub pull-request metadata confirms the merges named above. #483 and #484 remain open drafts, and their respective proposed audit scripts are absent on the pinned baseline. The baseline contains the shadow import, cutover, airborne, first-contact and parity-oracle modules. Subsequent exact-head ancestry and CI observations are recorded below. Not every historical file or CI job step has been independently revalidated; source presence does not establish equivalence, acceptance, or private execution. No private archive, local runner, historical mailbox or live game was accessed.

For the two candidate transfers, verify current main, exact path equality, open PR file manifests, reviewed dependency closure, prior action/approval/result identity, unresolved or uncertain effects, source provenance and fresh owner eligibility. Maintain fail-closed abstention; the drafts are not merge-ready. A historical pause remains a pause unless the operator explicitly changes it.

## Atomic reconciliation boundary

At the pinned source, `state.activate_shadow` requires a complete disposition map, permits only RETAIN or TRANSFER, and transfers only an exactly matching historical hold to a BLOCKED task opened by the same plan. Dependencies must already be CLOSED; overlap and unmatched transfers reject. `state.propose_cutover` allows a plan only for activation and checks its digest against the trusted observation manifest and operator approval. An ordinary manager pass is not an arbitrary hold-release operation. No RELEASE action exists in this contract.

For an already-active system, merged [#502](https://github.com/Nate27624/Wii-AI-Golf/pull/502) now provides a reviewed host-only one-hold transfer transition. It is separately authorized, not an ordinary worker or manager action. The host must independently establish settled external effects, paused admission/writers, no effective live leases or pending publication, exact repository/ref/head/goal and plan identity, closed dependencies, exact paths/resources and absence of conflicting ownership. The store recomputes the proposal, checks independent authorization, commits using nonforced CAS, indexes audit evidence and supports matching durable receipt replay. These requirements are not satisfied by this review. Keep all reservations; never edit the durable ref directly or reuse a stale activation approval. Completed work can remain retained; any future release semantics require a separate approved implementation and proof that no unreviewed effect or overlapping scope is exposed.

Required offline negative cases: missing disposition, unknown hold, nonmatching paths/resources, stale revision or fence, wrong dispatch epoch/goal, unclosed dependency, unresolved effect, competing task or hold, parked/closed task transfer, unauthorized release, lost response and duplicate request. Positive case: exact independently authorized transfer updates reservation, task status and history once, with all other reservations and goals preserved. Use synthetic state only; no production experiments.

**Review outcome:** all 22 RETAIN; zero transfers or releases authorized. Candidate sequencing: resolve the two draft audits and effect/overlap reviews before considering new allocations; verify the separately authorized host and all external-effect and writer-settlement gates before any hold mutation. No live research or training permission follows from this document.


## Subsequent source-only verification (2026-12-05)

Public main reviewed at `8f6bf02400a48114a8e8e85b8137334619c39ca1` (merge of #502). The GitHub comparison of #489's exact head `5d7e13d1685fa335075fe4950d41542bc84610be` against main reported that main was 94 commits ahead, zero behind, with that exact head as merge base. The constituent stack therefore survives in main; the closed child PR is not evidence of discarded work.

Exact-head pull-request workflow conclusions returned by GitHub (success for each listed run; individual job steps were not exhaustively re-read):

| PR | Workflow run IDs |
| --- | --- |
| #475 | 44982729152 |
| #476 | 45012461874 |
| #477 | 45012093920 |
| #478 | 45013786610, 45013786529 |
| #481 | 45015093461, 45015093403 |
| #482 | 45015903524 |
| #489 | 45481867085, 45481867199, 45481866961, 45481867108 |
| #490 | 45506223550, 45506223500, 45506223563, 45506223494 |
| #492 | 47557216838, 47557216813, 47557216924 |
| #493 | 47563115094, 47563115035, 47563115133 |
| #502 | 47583386666, 47583386734, 47583386685 |

For both conditional candidates #483 and #484, the observed PR file manifests contain only the respective study, audit script and test file. The fourth historical reservation is a dedicated offline workflow; its absence from the current PR diff does not prove that the reservation is unnecessary, that its historical effects are settled, or that a three-path transfer would meet the exact-scope contract. These two candidates are disjoint from one another and from this review's single document. A comprehensive current open-PR overlap scan, exact fourth-path provenance and independent effect settlement remain outstanding. No new allocation or transfer is recommended yet.

**Current disposition: RETAIN all 22.** The existence of #502 removes the source-capability gap, not the authorization or external-evidence gap. No live transition, private effect inspection, research resumption or release is requested.

## Successor review: source overlap and exact-scope gaps

Current main inspected at `cd323d1c4f1c8531ad8f14f6dd49549753417238`. The recent V3 review PRs #498, #500, #503 and #504 each modify a distinct documentation file; none overlaps this document or the two proposed S002 candidate audit scopes. The historical draft #455 and successor #483 have **exactly the same three changed paths**. They cannot be treated as independent implementations: preserve #455 provenance, reconcile the unique work in one reviewed successor, and document the historical draft disposition before any candidate transfer. #484 has three distinct changed paths and does not overlap #483 or #455.

Both dedicated fourth-path workflows (`.github/workflows/s002-selected-v0-offline.yml` and `.github/workflows/s002-accepted-power-boundary-offline.yml`) were absent at the inspected main and respective draft heads; the former was also absent at #455's head. This is source absence, not authority to shrink either reservation. A full historical PR/effect audit has not been performed. The targeted manifest check covers the known candidate predecessors and current V3 documentation cohort, not every historical open PR; a comprehensive overlap check remains a prerequisite to actual transfer.

No changes to runtime contracts or authorization are proposed. The document-only diff does not trigger the inspected physics, temporary-path, knowledge or V3 orchestration pull-request path filters. The manually dispatchable offline workflows would require exact-head Windows/Ubuntu execution to satisfy the canonical full-suite merge gate; absence of an automatically triggered check is not a pass. Keep the draft unmerged until that gate is established. All 22 recommendations remain RETAIN; no independent evidence of external-effect settlement has been obtained.
