"""Pure cutover policy for the existing V3 broker, not a second queue.

The integration must persist the returned record atomically with the existing
queue transition and receipt, and enforce the policy at admission and send.
Approval and observation objects are host-verified inputs, NOT authentication
or proof by themselves. Never deserialize worker-supplied objects as trusted.
"""
from dataclasses import dataclass
import re


class CutoverError(ValueError):
    pass


V2_ACTIVE = "V2_ACTIVE"
V2_DRAINING = "V2_DRAINING"
BOTH_FROZEN = "BOTH_FROZEN"
V3_ACTIVE = "V3_ACTIVE"
V3_DRAINING = "V3_DRAINING"
ROLLBACK_FROZEN = "ROLLBACK_FROZEN"
_EDGES = {
    V2_ACTIVE: (V2_DRAINING,),
    V2_DRAINING: (BOTH_FROZEN,),
    BOTH_FROZEN: (V3_ACTIVE, ROLLBACK_FROZEN),
    V3_ACTIVE: (V3_DRAINING,),
    V3_DRAINING: (ROLLBACK_FROZEN,),
    ROLLBACK_FROZEN: (V2_ACTIVE,),
}
_NEW = frozenset(("acquire", "manager_pass", "accept_artifact",
                  "prepare_publication", "dispatch_publication"))
_DRAIN = frozenset(("renew", "finish", "sweep", "cancel_publication",
                    "resolve_publication"))


def _require(ok, message):
    if not ok:
        raise CutoverError(message)


def _digest(value, size):
    return type(value) is str and re.fullmatch("[0-9a-f]{%d}" % size, value) is not None


def _count(value):
    return type(value) is int and value >= 0


@dataclass(frozen=True)
class PhaseRecord:
    phase: str = V2_ACTIVE
    epoch: int = 0
    manifest: str | None = None


@dataclass(frozen=True)
class Approval:
    """Verified host authorization bound to ONE exact transition and ledger tip."""
    source: str
    target: str
    epoch: int
    head: str
    goal: str
    manifest: str


@dataclass(frozen=True)
class Observation:
    """Host-observed capability/drain state at the actual transition boundary."""
    head: str
    goal: str
    manifest: str
    v2_active: int
    v3_active: int
    v2_pending: int | None
    v3_pending: int | None
    v2_new_work_disabled: bool
    v3_new_work_disabled: bool
    v2_dispatch_revoked: bool
    v3_dispatch_revoked: bool


def validate(record):
    _require(type(record) is PhaseRecord and type(record.phase) is str
             and record.phase in _EDGES and _count(record.epoch), "invalid phase record")
    _require((record.manifest is None and record.phase == V2_ACTIVE and record.epoch == 0)
             or _digest(record.manifest, 64), "invalid manifest")
    # Epoch changes when authority changes, not for each intermediate phase.
    if record.phase in (V3_ACTIVE, V3_DRAINING):
        _require(record.epoch % 2 == 1, "invalid V3 epoch")
    elif record.phase != ROLLBACK_FROZEN:
        _require(record.epoch % 2 == 0, "invalid V2 epoch")


def allows(record, generation, operation):
    """Dispatch-mode gate only; existing role, fence and review gates also apply."""
    validate(record)
    _require(type(generation) is str and generation in ("v2", "v3"), "invalid generation")
    _require(type(operation) is str and operation in _NEW | _DRAIN, "invalid operation")
    active = V2_ACTIVE if generation == "v2" else V3_ACTIVE
    draining = V2_DRAINING if generation == "v2" else V3_DRAINING
    return record.phase == active or (record.phase == draining and operation in _DRAIN)


def transition(record, target, approval, observation):
    """Return proposed record; caller must use exact-head CAS or fail closed.

    The broker must independently verify the approval and actual capability
    revocation, and serialize this transition with external effect admission.
    Unknown or unresolved effects block both freeze and activation.
    """
    validate(record)
    _require(type(target) is str and target in _EDGES[record.phase], "invalid transition")
    _require(type(approval) is Approval and type(observation) is Observation,
             "verified host inputs required")
    _require(type(approval.epoch) is int and approval.epoch == record.epoch
             and approval.source == record.phase and approval.target == target,
             "stale or different approval")
    _require(_digest(observation.head, 40) and _digest(observation.goal, 40)
             and _digest(observation.manifest, 64)
             and (approval.head, approval.goal, approval.manifest)
             == (observation.head, observation.goal, observation.manifest),
             "approval pin mismatch")
    _require(all(type(value) is bool for value in
                 (observation.v2_new_work_disabled, observation.v3_new_work_disabled,
                  observation.v2_dispatch_revoked, observation.v3_dispatch_revoked)),
             "invalid capability observation")
    _require(observation.v2_new_work_disabled and observation.v3_new_work_disabled,
             "new work not frozen")
    _require(_count(observation.v2_active) and _count(observation.v3_active)
             and all(value is None or _count(value) for value in
                     (observation.v2_pending, observation.v3_pending)),
             "invalid drain counts")
    if target == V2_DRAINING:
        _require(observation.v3_dispatch_revoked and observation.v3_active == 0
                 and observation.v3_pending == 0, "V3 must remain inert")
    elif target == V3_DRAINING:
        _require(observation.v2_dispatch_revoked and observation.v2_active == 0
                 and observation.v2_pending == 0, "V2 must remain inert")
    else:
        _require(observation.v2_dispatch_revoked and observation.v3_dispatch_revoked,
                 "both dispatch capabilities must be revoked")
        _require(observation.v2_active == observation.v3_active == 0
                 and observation.v2_pending == observation.v3_pending == 0,
                 "active work or unsettled effects")
    epoch = record.epoch
    if target == V3_ACTIVE:
        epoch += 1
    elif target == V2_ACTIVE:
        # Even if activation was abandoned before V3, invalidate old V2
        # assignments by allocating a fresh, even V2 epoch.
        epoch += 1 if epoch % 2 else 2
    result = PhaseRecord(target, epoch, observation.manifest)
    validate(result)
    return result
