"""Synthetic six-session dispatch/backlog regression on the real hot broker.

FakeGit is the existing disposable persistence transport, not a mock queue.
No live requests, credentials, private identifiers or timing claims.
"""
import copy
import unittest
from dataclasses import replace

from test_v3_github_store import FakeGit, BASE, BRANCH, progress
from wii_ai_golf.orchestration import broker, cutover, github_store, state


def task(path, *, role="S001", priority=10, dependencies=()):
    return state.new_task(role, priority, [path], [], dependencies, 485,
                          "Synthetic scoped work", "Synthetic test", progress())


def batch(prefix, count):
    return {f"{prefix}-{i}": task(f"synthetic/{prefix}/{i}.py", priority=i)
            for i in range(count)}


class DispatchProductivityTests(unittest.TestCase):
    def setUp(self):
        self.now = 1
        self.api = FakeGit()
        self.store = github_store.GitHubStore(self.api, "owner/repo", BRANCH)
        manager = state.new_task("S000", 0, [], [state.MANAGER_RESOURCE], [],
                                 485, "Synthetic review", "Synthetic test", progress())
        self.holds = {"legacy-hold": {"paths": ["synthetic/held"], "resources": []}}
        initial = state.initial({state.MANAGER: manager, **batch("initial", 2)},
                                self.holds, goal_sha="b"*40)
        self.store.bootstrap_test(BASE, initial, "seed")
        self.store.initialize_hot(self.store.read(), "hot-init")
        self.tokens = [str(i+1)*40 for i in range(6)]
        credentials = broker.Credentials([
            (broker.token_digest(token),
             broker.Principal(f"synthetic-session-{i}", frozenset(state.ROLES), i == 0))
            for i, token in enumerate(self.tokens)
        ])
        self.broker = broker.Broker(self.store, credentials, hot=True,
                                    clock=lambda: self.now, reviewer=lambda *args: True,
                                    cutover_authorizer=lambda *args: True)
        for target in (cutover.V2_DRAINING, cutover.BOTH_FROZEN, cutover.V3_ACTIVE):
            snap = self.store.read_hot()
            phase = state.dispatch_phase(snap.state) or cutover.PhaseRecord()
            obs = cutover.Observation(snap.head, snap.state["oversight"]["goal_sha"],
                                      "c"*64, 0, 0, 0, 0, True, True, True, True)
            approval = cutover.Approval(phase.phase, target, phase.epoch,
                                        obs.head, obs.goal, obs.manifest)
            # Retain all imported reservations using an explicit synthetic
            # activation plan; never bypass the production transition gate.
            if target == cutover.V3_ACTIVE:
                plan = {"evidence_sha256": "e"*64,
                        "holds": {k: "RETAIN" for k in self.holds}, "open": {}}
                pin = state.activation_plan_digest(plan)
                self.broker.transition_cutover(
                    target, replace(approval, manifest=pin),
                    replace(obs, manifest=pin), plan=plan)
            else:
                self.broker.transition_cutover(target, approval, obs)

    def request(self, worker, key, action, payload=None):
        return self.broker.request(self.tokens[worker], key, action, payload or {},
                                   require_managed=True, expected_epoch=1)

    def snapshot(self):
        return self.store.read_hot().state

    def claim(self, worker, key):
        result = self.request(worker, key, "acquire")
        return {k: result["lease"][k] for k in ("task", "run_id", "fence")}

    def review(self, lease, key, additions=None, revision=None):
        return self.request(0, key, "manager_pass", {
            **lease, "observed_revision": self.snapshot()["revision"] if revision is None else revision,
            "progress": progress(), "additions": additions or {}})

    def finish(self, worker, lease, key, outcome="CLOSED"):
        return self.request(worker, key, "finish",
                            {**lease, "outcome": outcome, "progress": progress()})

    def assert_holds_and_unique(self):
        current = self.snapshot()
        self.assertEqual(current["holds"], self.holds)
        active = [t for t in current["tasks"].values() if t["status"] == "IN_PROGRESS"]
        for i, left in enumerate(active):
            for right in active[i+1:]:
                self.assertFalse(state.resources_conflict(left, right))
        self.assertEqual(len(active), len({t["run"] for t in active}))

    def test_six_sessions_deplete_refill_and_release(self):
        manager = self.claim(0, "manager-1")
        self.assertEqual(manager["task"], state.MANAGER)
        first = self.claim(1, "first")
        second = self.claim(2, "second")
        for worker in (3, 4, 5):
            before = self.store.read_hot().head
            self.assertTrue(self.request(worker, "idle", "acquire")["idle"])
            self.assertEqual(self.store.read_hot().head, before)
        # Manager still owns review; existing workers progress independently.
        revision = self.snapshot()["revision"]
        self.now += 1
        self.request(1, "checkpoint", "renew", {**first, "progress": progress()})
        with self.assertRaises(state.LeaseError):
            self.review(manager, "stale-review", batch("refill", 5), revision)
        self.assertNotIn("refill-0", self.snapshot()["tasks"])
        self.review(manager, "fresh-review", batch("refill", 5))
        self.assertEqual(self.snapshot()["tasks"][state.MANAGER]["status"], "OPEN")
        self.assertNotIn(state.MANAGER, state.dispatch_candidates(
            self.snapshot(), list(state.ROLES), self.now))
        extra = {worker: self.claim(worker, "after-refill") for worker in (0, 3, 4, 5)}
        leases = {1: first, 2: second, **extra}
        self.assertEqual(len({x["task"] for x in leases.values()}), 6)
        self.assert_holds_and_unique()
        self.assertEqual(sum(t["status"] == "OPEN" and k != state.MANAGER
                             for k, t in self.snapshot()["tasks"].items()), 1)
        with self.assertRaises(broker.AdmissionError):
            self.request(1, "double-claim", "acquire")
        self.finish(1, first, "first-done")
        replacement = self.claim(1, "replacement")
        self.assertNotEqual(first["task"], replacement["task"])
        leases[1] = replacement
        for worker, lease in leases.items():
            self.finish(worker, lease, "final-finish")
        self.assert_holds_and_unique()
        self.assertTrue(self.request(2, "empty-again", "acquire")["idle"])
        manager = self.claim(0, "manager-2")
        self.assertEqual(manager["task"], state.MANAGER)
        self.review(manager, "refill-again", batch("next", 6))
        self.assertEqual(len([k for k, t in self.snapshot()["tasks"].items()
                              if k != state.MANAGER and t["status"] == "OPEN"]), 6)

    def test_replenish_proactively_and_reject_reserved_scope(self):
        manager = self.claim(0, "manager")
        first = self.claim(1, "first")
        # One specialist remains available; refill before it is consumed.
        before = copy.deepcopy(self.snapshot())
        for path in ("synthetic/initial/0.py", "SYNTHETIC/INITIAL",
                     "synthetic/held/child.py"):
            with self.subTest(path=path), self.assertRaises(state.LeaseError):
                self.review(manager, "bad-"+str(len(path)), {"overlap": task(path)})
            self.assertEqual(self.snapshot(), before)
        self.review(manager, "proactive", batch("future", 6))
        self.assert_holds_and_unique()
        self.finish(1, first, "done")
        manager = self.claim(0, "manager-again")
        # CLOSED rows retain reservation, not capacity.
        before = copy.deepcopy(self.snapshot())
        with self.assertRaises(state.LeaseError):
            self.review(manager, "closed-overlap", {"conflict": task("synthetic/initial/0.py")})
        self.assertEqual(self.snapshot(), before)
        self.review(manager, "release-review")
        self.assert_holds_and_unique()

    def test_cross_session_and_expired_fence_cannot_renew(self):
        manager = self.claim(0, "manager")
        self.review(manager, "refill", batch("future", 4))
        first = self.claim(1, "first")
        with self.assertRaises(broker.AdmissionError):
            self.request(2, "steal", "renew", first)
        self.now += state.V3_LEASE_SECONDS
        replacement = self.claim(2, "replacement")
        self.assertEqual(first["task"], replacement["task"])
        self.assertEqual(replacement["fence"], first["fence"] + 1)
        with self.assertRaises((broker.AdmissionError, state.LeaseError)):
            self.request(1, "late", "renew", first)
        self.assert_holds_and_unique()


if __name__ == "__main__":
    unittest.main()
