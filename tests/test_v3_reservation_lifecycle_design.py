"""Offline executable lifecycle specification, NOT a deployed transition."""
import copy
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from wii_ai_golf.orchestration import state as v3


def checkpoint(label):
    return {"head": "a"*40, "next": label, "summary": "Synthetic offline evidence",
            "evidence": ["synthetic-evidence"]}


def task(path, *, deps=(), resources=()):
    return v3.new_task("S003", 10, [path], list(resources), list(deps), 485,
                       "Synthetic objective", "Synthetic acceptance", checkpoint("initial"))


def fixture(outcome="CLOSED", *, dependent=False):
    manager = v3.new_task("S000", 0, [], [v3.MANAGER_RESOURCE], [], 485,
                          "Synthetic review", "Synthetic acceptance", checkpoint("review"))
    tasks = {v3.MANAGER: manager, "work": task("src/example.py")}
    if dependent:
        tasks["consumer"] = task("tests/consumer.py", deps=["work"])
    state = v3.initial(tasks, {"historical": {"paths": ["src/historical.py"], "resources": []}},
                       goal_sha="b"*40)
    state, _ = v3.hot_projection(state)
    state["dispatch"] = {"phase": "V3_ACTIVE", "epoch": 1, "manifest": "c"*64}
    state, fence = v3.acquire(state, "work", "run-old", "S003", 1,
                              cold_run_exists=lambda _: False)
    state = v3.finish(state, "work", "run-old", fence, 2, outcome, checkpoint("finished"))
    return v3.compact_hot(state)


def plan_for(state):
    return {"revision": state["revision"], "epoch": state["dispatch"]["epoch"],
            "goal": state["oversight"]["goal_sha"], "task": "work",
            "prior_row": copy.deepcopy(state["tasks"]["work"]),
            "evidence_sha256": "d"*64, "objective": "Reviewed follow-up",
            "acceptance": "Independent offline validation", "checkpoint": checkpoint("follow-up")}


def model_continuation_spec(state, plan, now, *, authorization, effects_settled,
                            admission_paused, pending_publication):
    """Test-only transition oracle. Booleans model trusted host attestations.

    Real storage must authenticate them and CAS-bind the complete plan,
    prior task row, archive root and new state; this function grants nothing.
    """
    v3.validate(state)
    v3.require(authorization is True and effects_settled is True
               and admission_paused is True and pending_publication is False,
               "missing host attestations")
    v3.fields(plan, ("revision", "epoch", "goal", "task", "prior_row",
                     "evidence_sha256", "objective", "acceptance", "checkpoint"))
    phase = v3.dispatch_phase(state)
    v3.require(state["version"] == 3 and phase is not None
               and phase.phase == "V3_ACTIVE", "managed active V3 required")
    v3.require(type(plan["revision"]) is int and plan["revision"] == state["revision"]
               and type(plan["epoch"]) is int and plan["epoch"] == phase.epoch
               and plan["goal"] == state["oversight"]["goal_sha"], "stale plan")
    v3.require(type(plan["evidence_sha256"]) is str
               and re.fullmatch("[0-9a-f]{64}", plan["evidence_sha256"]), "evidence")
    v3.require(type(now) is int and now >= state["clock"], "clock rollback")
    v3.require(not any(r["status"] == "IN_PROGRESS" for r in state["runs"].values()),
               "drain required")
    key = v3.ident(plan["task"])
    v3.require(key != v3.MANAGER and key in state["tasks"], "specialist required")
    row = state["tasks"][key]
    v3.require(json.dumps(plan["prior_row"], sort_keys=True, allow_nan=False) ==
               json.dumps(row, sort_keys=True, allow_nan=False)
               and row["status"] in ("CLOSED", "BLOCKED")
               and row["run"] is None, "exact terminal row required")
    v3.require(not any(key in t["dependencies"] for t in state["tasks"].values()),
               "reverse dependencies require versioned migration")
    v3.require(all(state["tasks"][d]["status"] == "CLOSED" for d in row["dependencies"]),
               "unclosed dependency")
    v3.require(not any(v3.resources_conflict(row, h) for h in state["holds"].values())
               and not any(v3.resources_conflict(row, other)
                           for k, other in state["tasks"].items() if k != key),
               "scope conflict")
    v3.checkpoint(plan["checkpoint"])
    candidate = copy.deepcopy(state)
    candidate["clock"] = now
    candidate["tasks"][key].update(status="OPEN", objective=plan["objective"],
                                  acceptance=plan["acceptance"],
                                  checkpoint=copy.deepcopy(plan["checkpoint"]))
    candidate["oversight"]["epoch"] += 1
    return v3.commit(state, candidate)


ATTEST = {"authorization": True, "effects_settled": True,
          "admission_paused": True, "pending_publication": False}


class DeployedDenialTests(unittest.TestCase):
    def test_manager_cannot_reallocate_terminal_scope(self):
        for outcome in ("CLOSED", "BLOCKED"):
            state, cold = fixture(outcome)
            state, fence = v3.acquire(state, v3.MANAGER, "manager", "S000", 3,
                                      cold_run_exists=lambda k: k in cold)
            before = copy.deepcopy(state)
            with self.subTest(outcome=outcome), self.assertRaisesRegex(
                    v3.LeaseError, "overlapping canonical task reservation"):
                v3.manager_pass(state, "manager", fence, 4, state["revision"],
                                checkpoint("review"), additions={"successor": task("SRC/EXAMPLE.py")})
            self.assertEqual(state, before)

    def test_existing_transfer_is_not_generic_reopen(self):
        state, _ = fixture()
        plan = {"revision": state["revision"], "epoch": 1,
                "goal": state["oversight"]["goal_sha"], "evidence_sha256": "d"*64,
                "task": "work", "expected_hold": {"paths": ["src/example.py"], "resources": []},
                "role": "S003", "priority": 10, "objective": "follow-up",
                "acceptance": "review", "checkpoint": checkpoint("follow-up"), "dependencies": []}
        with self.assertRaisesRegex(v3.LeaseError, "exact blocked task hold required"):
            v3.propose_hold_transfer(state, plan, 3)


class ProposedLifecycleTests(unittest.TestCase):
    def test_same_task_preserves_scope_history_fence_and_holds(self):
        for outcome in ("CLOSED", "BLOCKED"):
            state, cold = fixture(outcome)
            before, old_archive = copy.deepcopy(state), copy.deepcopy(cold)
            candidate = model_continuation_spec(state, plan_for(state), 3, **ATTEST)
            self.assertEqual(state, before)
            self.assertEqual(cold, old_archive)
            self.assertEqual(candidate["holds"], before["holds"])
            self.assertEqual(candidate["archived_fences"], before["archived_fences"])
            self.assertEqual(candidate["revision"], before["revision"]+1)
            self.assertEqual(candidate["oversight"]["epoch"], before["oversight"]["epoch"]+1)
            for field in ("paths", "resources", "role", "priority", "dependencies", "thread", "fence"):
                self.assertEqual(candidate["tasks"]["work"][field], before["tasks"]["work"][field])
            self.assertEqual(candidate["tasks"]["work"]["checkpoint"], checkpoint("follow-up"))
            with self.assertRaises(v3.LeaseError):
                v3.acquire(candidate, "work", "run-old", "S003", 4,
                           cold_run_exists=lambda k: k in cold)
            newer, fence = v3.acquire(candidate, "work", "run-new", "S003", 4,
                                      cold_run_exists=lambda k: k in cold)
            self.assertEqual(fence, 2)
            with self.assertRaises(v3.LeaseError):
                v3.renew(newer, "work", "run-old", 1, 5)
            with self.assertRaises(v3.LeaseError):
                v3.finish(newer, "work", "run-old", 1, 5, "CLOSED", checkpoint("forged"))
            self.assertEqual(newer["tasks"]["work"]["run"], "run-new")
            self.assertEqual(cold["run-old"]["receipt"], checkpoint("finished"))

    def test_unknown_effect_or_authority_fails_closed(self):
        state, _ = fixture()
        before = copy.deepcopy(state)
        for key, value in (("authorization", False), ("effects_settled", None),
                           ("admission_paused", False), ("pending_publication", True),
                           ("pending_publication", None)):
            args = {**ATTEST, key: value}
            with self.subTest(key=key, value=value), self.assertRaises(v3.LeaseError):
                model_continuation_spec(state, plan_for(state), 3, **args)
            self.assertEqual(state, before)

    def test_stale_plan_replay_and_changed_prior_row(self):
        state, _ = fixture()
        plan = plan_for(state)
        candidate = model_continuation_spec(state, plan, 3, **ATTEST)
        with self.assertRaises(v3.LeaseError):
            model_continuation_spec(candidate, plan, 4, **ATTEST)
        for key, value in (("revision", state["revision"]-1), ("epoch", 3),
                           ("goal", "e"*40), ("evidence_sha256", "unknown")):
            with self.subTest(key=key), self.assertRaises(v3.LeaseError):
                model_continuation_spec(state, {**plan, key: value}, 3, **ATTEST)
        changed = copy.deepcopy(plan)
        changed["prior_row"]["checkpoint"] = checkpoint("other")
        with self.assertRaises(v3.LeaseError):
            model_continuation_spec(state, changed, 3, **ATTEST)
        alias = copy.deepcopy(plan)
        alias["prior_row"]["fence"] = True  # bool compares equal to int in Python
        with self.assertRaises(v3.LeaseError):
            model_continuation_spec(state, alias, 3, **ATTEST)

    def test_dependency_consumers_and_active_runs_block(self):
        state, _ = fixture(dependent=True)
        with self.assertRaisesRegex(v3.LeaseError, "reverse dependencies"):
            model_continuation_spec(state, plan_for(state), 3, **ATTEST)
        state, cold = fixture()
        state, _ = v3.acquire(state, v3.MANAGER, "manager", "S000", 3,
                              cold_run_exists=lambda k: k in cold)
        with self.assertRaisesRegex(v3.LeaseError, "drain required"):
            model_continuation_spec(state, plan_for(state), 4, **ATTEST)

    def test_historical_hold_and_case_alias_conflict_block(self):
        state, _ = fixture()
        held = copy.deepcopy(state)
        held["holds"]["other"] = {"paths": ["SRC"], "resources": []}
        v3.validate(held)
        with self.assertRaisesRegex(v3.LeaseError, "scope conflict"):
            model_continuation_spec(held, plan_for(held), 3, **ATTEST)

    def test_nonterminal_or_manager_cannot_reopen(self):
        state, _ = fixture()
        opened = model_continuation_spec(state, plan_for(state), 3, **ATTEST)
        with self.assertRaises(v3.LeaseError):
            model_continuation_spec(opened, plan_for(opened), 4, **ATTEST)
        p = plan_for(state)
        p["task"] = v3.MANAGER
        p["prior_row"] = state["tasks"][v3.MANAGER]
        with self.assertRaises(v3.LeaseError):
            model_continuation_spec(state, p, 3, **ATTEST)


    def test_unclosed_prerequisite_and_other_terminal_reservation(self):
        state, _ = fixture()
        blocked = copy.deepcopy(state)
        blocked["tasks"]["prerequisite"] = task("tests/prerequisite.py")
        blocked["archived_fences"]["prerequisite"] = 0
        blocked["tasks"]["work"]["dependencies"] = ["prerequisite"]
        v3.validate(blocked)
        with self.assertRaisesRegex(v3.LeaseError, "unclosed dependency"):
            model_continuation_spec(blocked, plan_for(blocked), 3, **ATTEST)
        conflicting = copy.deepcopy(state)
        conflicting["tasks"]["other"] = task("SRC/EXAMPLE.py")
        conflicting["tasks"]["other"]["status"] = "CLOSED"
        conflicting["archived_fences"]["other"] = 0
        v3.validate(conflicting)
        with self.assertRaisesRegex(v3.LeaseError, "scope conflict"):
            model_continuation_spec(conflicting, plan_for(conflicting), 3, **ATTEST)


if __name__ == "__main__":
    unittest.main()
