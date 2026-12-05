# V3 live chat entry and continuation

This is a worker-facing navigation guide, not a lease or a second queue. The current **private LocalOps main** `V3_AGENT_ENTRY.md` and production Work Queue govern dispatch, even if older public documents describe V2. Read them on every new chat and every `C`. Preserve the safety, scope and merge gates in [AGENTS.md](../AGENTS.md) and [merging.md](../merging.md).

## Operator entry and same-chat continuation

The operator explicitly enables the current project/acceptance run; an ordinary `C` then means recover the existing session and continue its assigned task. In a genuinely new chat, check operator pause and the current private state ref `orchestration/v3-state` (dispatch phase, epoch and authoritative clock). If active and authorized, generate one independent random 32-character lowercase hexadecimal session ID. Keep it and every outstanding request ID in the same chat. Do not choose a role, borrow another session, fall back to V2, or create speculative extra sessions. No issue, scheduled workflow or queue entry can awaken a dormant ChatGPT chat.

## Cloud mailbox

Use the private LocalOps repository specified in the live entry document, never the public project repository as a mailbox. Create a single issue titled `[LOCALOPS-v3-cloud-session]` with a JSON body containing these exact top-level fields. The following is a **placeholder schema**, not an actual request:

```json
{
  "schema": "localops-v3-session",
  "project": "wii-golf",
  "session": "<unique 32 lowercase hex>",
  "expected_epoch": 1,
  "action": "acquire",
  "payload": {}
}
```

Replace the placeholder and use the currently verified epoch, not a hard-coded historical value. Authenticate using the approved connection; do not request or expose tokens. Retain the issue number, numeric issue ID and exact UTF-8 body. Do not edit the request after submission. If submission is uncertain, reconcile the original issue/session before any new request. An open or closed issue, a successful workflow, a comment by a human or an HTTP response from issue creation is not a lease.

| Action | Payload (placeholder field names only) | When |
| --- | --- | --- |
| acquire | empty object | New authorized session, or verified idle session eligible for work |
| context | empty object, or exact task, run_id, fence | Recover current session; recover missing assignment; never acquires |
| renew | task, run_id, fence; optional progress | Before expiry; preserve checkpoint |
| finish | task, run_id, fence, outcome, progress | Release or complete a worker task |
| manager_pass | task, run_id, fence, observed_revision, progress; optional additions, priorities, retire | Current manager only, with verified queue and goal |

The current broker validates exact payloads. A progress object has `head` (source commit SHA or null), `summary`, `next` and `evidence` (bounded unique identifiers, not private URLs, raw logs or paths). Worker finish outcomes are OPEN, BLOCKED, PARKED or CLOSED, according to actual disposition. Use OPEN for an unfinished voluntary release; CLOSED only when acceptance is met. Manager releases ordinarily use manager_pass, not worker finish.

## Receipt and current ownership checks

Read the actual issue and its `LOCALOPS_RESULT_V3_SESSION` receipt. Require the authentic GitHub Actions numeric actor 41898282, matching numeric issue ID, session, SHA-256 of the exact stored request body, schema and successful broker status. Check the requested epoch against current dispatch and the assignment epoch when present. Receipt replay is not a renewal. If receipt and request differ, the action fails, or the receipt is missing, stop new effects and reconcile the same issue. Do not send an additional acquire or renew while its predecessor is uncertain.

Use the included assignment when available: committed state head and revision, goal, role, task objective, acceptance, allowed paths/resources, dependencies and durable checkpoint. If absent or marked context_required, request context under the existing session and exact lease. An idle response grants no source permissions. Verify the current effective task/run/fence and actual expiry against the authoritative private state and current trusted time, not just a stale persisted clock or prior receipt. Confirm dependencies and exclusive scope; an active run without recovered assignment is insufficient. A successful renewal may return only a committed head/revision; verify the matching live run and new deadline in authoritative state before proceeding. Do not claim a receipt includes fields it does not include.

Managed acquisitions and renewals currently use a 300-second inactivity window; historical 120-second leases retain their recorded expiration until valid renewal. Use the actual deadline, not an assumed duration. Renew early enough for queue/runner latency (preferably with at least half the window remaining); include the latest bounded checkpoint when changed. At expiry, pause all task work and writes, recover with context, and reacquire only when eligible. A newer fence invalidates the older run even if the older chat is still open. No indefinite polling or background heartbeat from a dormant chat is implied.

## Bounded work and handoff

Read current source instructions, exact main, relevant open PRs and ownership/overlap gates. Work only on assigned paths and resources, on a dedicated reviewed branch. Before each substantive write, recheck the current fence and time; do not expand scope, release historical holds, bypass branch protection or perform separately unauthorized local/live actions. Preserve sanitized evidence, test outcomes, uncertainty and exact source/PR head in the private checkpoint; keep private receipt bodies, actual sessions, tokens and raw captures out of public PRs.

On `C`, first reread the live entry document, reconcile the pending request, and renew if needed. Recover the same checkpoint and draft branch rather than duplicating work. If the operator hands work to a new chat, the outgoing worker checkpoints and releases through an authenticated terminal action; the new chat creates its own session and obtains a fresh broker assignment. It must not assume the predecessor's role or fence. If the outgoing chat cannot act, the broker's expiry and recovery process governs reassignment. A terminal receipt plus current state verification establishes release; an expired lease does not mean the task is completed.

A due eligible manager receives the manager task via the same broker, not a permanent chat label. The manager uses canonical queue state and observed revision to allocate independent OPEN tasks through a fenced manager_pass. It cannot rewrite active objectives, silently transfer holds or use advisory comments as assignments. Operator prompts need not relay role-specific instructions. On pause, stop new acceptance/acquisition and follow the current operator and broker rules for existing leases.

## Follow-up documentation (not authorized by this guide)

The historical root AGENTS.md and ONBOARDING.md still need a separately allocated, reviewed alignment: make private V3 entry the first action, mark V2 roster/CLAIM and local mailbox as historical, replace fixed 120-second continuation wording with the actual deadline and current managed lease policy, and replace manual role handoff with checkpoint/release/reacquisition. Keep all independent merge, privacy and live-action restrictions. These files are held; this guide does not edit them or authorize their transfer.

## Review checklist

- New chat creates one unique session; repeated C recovers it.
- Unknown or pending request stops duplicate operations.
- Authentic receipt, exact body digest, live fence, epoch, current deadline and assignment verified.
- Missing assignment, blocked dependencies, stale fence or expiry stop work.
- Renewal response without assignment is resolved through current authoritative state.
- Finish/release and successor use durable checkpoint; no V2 fallback or private data in public evidence.
- No claim of five-worker acceptance without independent live receipts and overlapping current leases.
