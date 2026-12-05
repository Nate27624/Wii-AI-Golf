# Project onboarding

**Status: V3 staged, V2 authoritative until explicit cutover.** Read [AGENTS.md](AGENTS.md) and [merging.md](merging.md) for current permissions and merge rules. This document does not replace them or confer a lease.

## FIRST ACTION — LocalOps / Work Queue ownership

Every new chat or CONTINUE begins by checking the authoritative dispatch mode and obtaining or verifying one task claim. **No substantive work without a verified claim.** Unassigned reviews are not an exception. Only ownership checks, onboarding and assignment/recovery requests may precede the claim. A generic CONTINUE, read-only LocalOps console, GitHub login, old chat or synthetic lifecycle result grants no ownership.

- **V2 authoritative (current):** read the live roster and CLAIM on the canonical owner thread. If unassigned, request allocation on [#320](https://github.com/Nate27624/Wii-AI-Golf/pull/320). If the named manager is unavailable, use [manager recovery](docs/v2-agent-continuity.md#manager-recovery-no-permanent-chat-owner): escalate directly to the operator for explicit sole-manager succession, not an indefinite wait for the old chat. A completed V2 implementation is not a live manager lease; it is also not proof that the previous manager has relinquished coordination. Do not invent a timeout-based V2 takeover.
- **V3 active (only after reviewed cutover):** authenticate to the approved broker, atomically acquire eligible work or verify the current live run/fence. S000-MANAGER is a permanent task, never a permanent chat owner. An eligible, manager-authorized worker can acquire a due, unleased manager task without the former manager's permission. The broker's trusted 120-second inactivity deadline expires the run, not the task; it reopens unfinished work and rejects stale fences. After a management pass, release S000-MANAGER to OPEN; only the review cadence governs when it is due. No worker may assume that its credentials confer the manager capability. If the broker is inaccessible or no authorized manager-capable worker exists, report the specific blocker; do not fall back to V2 or bypass the broker.

## Start here

- [GOALS.md](GOALS.md): operator objectives and non-negotiable constraints.
- [ROADMAP.md](ROADMAP.md): milestones and acceptance gates, not a dispatch list.
- [FINDINGS.md](FINDINGS.md): curated, bounded research claims and provenance.
- [V3 architecture](docs/v3-orchestration.md) and [migration issue #485](https://github.com/Nate27624/Wii-AI-Golf/issues/485): current migration context.

## Universal worker procedure (after activation)

1. Verify active V3 authority and authenticate to the approved broker; atomically acquire eligible work or verify the live task/run/fence. The permanent S000 manager is first in the display and preferred when due and eligible. If idle/blocked, report that without substantive work.
2. Read current knowledge and the sole merge contract before starting assigned work.
3. Read the permanent task objective, acceptance, scope, dependencies and durable history. Verify current source head, permissions and evidence.
4. Work only within the assigned fence and scope. Checkpoint and renew before the 120-second inactivity deadline. An expired run closes and unfinished work reopens; it is not a completed task.
5. Record exact source/PR head, executed checks, findings, uncertainty and next action. Finish/release atomically through the authorized broker. Stale tokens cannot publish or finish.

Until cutover use the V2 roster and claim procedure instead. The manager curates shared knowledge, not operator goals. LocalOps is the sole human Work Queue console; golf.py and research_cli.py remain project-specific commands. Neither the console nor a GitHub comment launches an AI worker.

No private data publication, live Dolphin action, training or local permission expansion without the applicable separate authorization. A failed gate blocks work rather than creating new authority. See [merging.md](merging.md).
