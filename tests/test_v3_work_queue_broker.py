"""Offline Work Queue broker admission tests; no real credentials or source writes."""
import copy
import json
import threading
from concurrent.futures import ThreadPoolExecutor
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from wii_ai_golf.orchestration import broker as b
from wii_ai_golf.orchestration import github_store as storage
from wii_ai_golf.orchestration import state as model
from test_v3_github_store import FakeGit, BASE, BRANCH, initial, progress, task


class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.api = FakeGit()
        self.store = storage.GitHubStore(self.api, "owner/repo", BRANCH)
        self.store.bootstrap_test(BASE, initial(), "seed")
        self.now = 1
        self.allow_review = True
        self.reviews = []
        self.tokens = {k: k * 40 for k in ("m", "a", "b", "s", "r")}
        self.credentials = b.Credentials([
            (b.token_digest(self.tokens["m"]), b.Principal("manager", frozenset({"S000"}), True)),
            (b.token_digest(self.tokens["a"]), b.Principal("alpha", frozenset({"S000"}))),
            (b.token_digest(self.tokens["b"]), b.Principal("beta", frozenset({"S000"}))),
            (b.token_digest(self.tokens["s"]), b.Principal("sweeper", frozenset(), False, True)),
            (b.token_digest(self.tokens["r"]), b.Principal("operator-read", frozenset(), read_only=True)),
        ])
        def review(principal, action, payload, current):
            self.reviews.append((principal.identity, action))
            return self.allow_review
        self.broker = b.Broker(self.store, self.credentials, clock=lambda: self.now,
                               reviewer=review)

    def req(self, who, request_id, action, payload=None):
        return self.broker.request(self.tokens[who], request_id, action,
                                   {} if payload is None else payload)

    def lease(self, who, request_id):
        result = self.req(who, request_id, "acquire")["lease"]
        return {k: result[k] for k in ("task", "run_id", "fence")}

    def test_authentication_and_no_worker_supplied_time_or_role(self):
        with self.assertRaises(b.AdmissionError):
            self.broker.request("x" * 40, "x", "acquire", {})
        for payload in ({"now": 999}, {"role": "S000"}, {"task": model.MANAGER}):
            with self.assertRaises(b.AdmissionError):
                self.req("a", "bad", "acquire", payload)
        self.assertEqual(self.api.patch_count, 1)
        with self.assertRaises(b.AdmissionError):
            self.req("a", "sweep", "sweep")

    def test_manager_first_specialist_concurrency_and_global_visibility(self):
        m = self.lease("m", "manager-1")
        a = self.lease("a", "alpha-1")
        self.assertEqual(m["task"], model.MANAGER)
        self.assertNotEqual(a["task"], model.MANAGER)
        self.assertEqual(self.broker.status(self.tokens["m"])["state"]["tasks"][a["task"]]["status"],
                         "IN_PROGRESS")
        with self.assertRaises(b.AdmissionError):
            self.req("a", "another", "acquire")

    def test_only_authenticated_owner_can_renew_finish_or_manage(self):
        a = self.lease("a", "alpha")
        for action, extra in (("renew", {}), ("finish", {"outcome": "CLOSED", "progress": progress()}),
                              ("manager_pass", {"observed_revision": self.store.read().state["revision"],
                                                "progress": progress()})):
            with self.assertRaises(b.AdmissionError):
                self.req("b", action, action, {**a, **extra})
        with self.assertRaises(b.AdmissionError):
            self.req("a", "fake-manager", "manager_pass",
                     {**a, "observed_revision": self.store.read().state["revision"],
                      "progress": progress()})

    def test_idempotent_receipt_replay_and_conflicting_request(self):
        first = self.req("a", "claim", "acquire")
        patches = self.api.patch_count
        self.now = 2
        second = self.req("a", "claim", "acquire")
        self.assertTrue(second["replayed"])
        self.assertEqual(first["lease"], second["lease"])
        self.assertEqual(self.api.patch_count, patches)
        with self.assertRaises(b.AdmissionError):
            self.req("a", "claim", "sweep")
        self.now = first["lease"]["expires"]
        expired = self.req("a", "claim", "acquire")
        self.assertFalse(expired["lease"]["active"])
        self.assertEqual(self.api.patch_count, patches)

    def test_expired_worker_cannot_finish_and_sweeper_reopens(self):
        a = self.lease("a", "claim")
        self.now = 121
        with self.assertRaises(model.LeaseError):
            self.req("a", "late", "renew", a)
        effective = self.broker.status(self.tokens["m"])
        self.assertEqual(effective["state"]["tasks"][a["task"]]["status"], "OPEN")
        self.req("s", "sweep", "sweep")
        self.assertEqual(self.store.read().state["runs"][a["run_id"]]["outcome"], "EXPIRED")
        again = self.lease("b", "next")
        self.assertEqual(again["task"], a["task"])
        self.assertEqual(again["fence"], a["fence"] + 1)

    def test_checkpoint_review_required_and_heartbeat_without_progress(self):
        a = self.lease("a", "claim")
        self.allow_review = False
        self.now = 2
        self.req("a", "heartbeat", "renew", a)
        count = self.api.patch_count
        with self.assertRaises(b.AdmissionError):
            self.req("a", "bad-result", "finish",
                     {**a, "outcome": "CLOSED", "progress": progress()})
        self.assertEqual(count, self.api.patch_count)
        self.allow_review = True
        self.req("a", "good-result", "finish",
                 {**a, "outcome": "CLOSED", "progress": progress()})
        self.assertEqual(self.store.read().state["tasks"][a["task"]]["status"], "CLOSED")
        self.assertIn(("alpha", "finish"), self.reviews)

    def test_manager_pass_preserves_active_specialist_and_releases(self):
        m = self.lease("m", "manager")
        a = self.lease("a", "alpha")
        revision = self.store.read().state["revision"]
        before = copy.deepcopy(self.store.read().state["tasks"][a["task"]])
        self.req("m", "review", "manager_pass",
                 {**m, "observed_revision": revision, "progress": progress(),
                  "additions": {"new": task(["new/file.py"])}})
        after = self.store.read().state
        self.assertEqual(after["tasks"][a["task"]], before)
        self.assertEqual(after["tasks"][model.MANAGER]["status"], "OPEN")
        self.assertIn("new", after["tasks"])
        self.assertNotIn(model.MANAGER, self.broker.status(self.tokens["m"])["eligible"])

    def test_clock_rollback_and_review_expiry(self):
        a = self.lease("a", "claim")
        self.now = 0
        with self.assertRaises(b.AdmissionError):
            self.req("a", "rollback", "renew", a)
        self.now = 2
        def slow(*args):
            self.now = 121
            return True
        broker = b.Broker(self.store, self.credentials, clock=lambda: self.now, reviewer=slow)
        with self.assertRaises(model.LeaseError):
            broker.request(self.tokens["a"], "slow", "finish",
                           {**a, "outcome": "CLOSED", "progress": progress()})

    def test_lost_ref_response_and_no_blind_replay(self):
        self.api.lose_response = True
        first = self.req("a", "claim", "acquire")
        self.assertTrue(first["replayed"])
        patches = self.api.patch_count
        self.req("a", "claim", "acquire")
        self.assertEqual(patches, self.api.patch_count)

    def test_no_review_callback_fails_closed(self):
        a = self.lease("a", "claim")
        broker = b.Broker(self.store, self.credentials, clock=lambda: self.now)
        with self.assertRaises(b.AdmissionError):
            broker.request(self.tokens["a"], "result", "finish",
                           {**a, "outcome": "CLOSED", "progress": progress()})


    def test_manager_always_displayed_first_and_history_is_durable(self):
        m = self.lease("m", "manager")
        a = self.lease("a", "alpha")
        self.assertEqual(self.broker.status(self.tokens["a"])["task_order"][0], model.MANAGER)
        self.assertNotIn(model.MANAGER, self.broker.status(self.tokens["a"])["eligible"])
        self.now = 2
        self.req("a", "renew", "renew", a)
        self.req("a", "renew", "renew", a)
        self.now = 122
        self.assertEqual(self.broker.status(self.tokens["m"])["task_order"][0], model.MANAGER)
        self.req("s", "sweep", "sweep")
        count = self.api.patch_count
        events = self.broker.task_history(self.tokens["m"], a["task"])["events"]
        kinds = [x["kind"] for x in events]
        for kind in ("created", "claimed", "renewed", "expired"):
            self.assertEqual(kinds.count(kind), 1)
        self.assertEqual(self.api.patch_count, count)
        self.assertTrue(all(x["task"] == a["task"] for x in events))
        with self.assertRaises(b.AdmissionError):
            self.broker.task_history("x" * 40, a["task"])

    def test_history_pagination_and_invalid_cursor(self):
        a = self.lease("a", "alpha")
        self.now = 2
        self.req("a", "renew", "renew", a)
        first = self.broker.task_history(self.tokens["m"], a["task"], limit=1)
        self.assertEqual(first["next_cursor"], 1)
        second = self.broker.task_history(self.tokens["m"], a["task"], limit=1,
                                          cursor=first["next_cursor"])
        self.assertEqual(second["next_cursor"], 0)
        third = self.broker.task_history(self.tokens["m"], a["task"], limit=1, cursor=0)
        self.assertIsNone(third["next_cursor"])
        self.assertEqual([x["kind"] for x in third["events"]], ["created"])
        with self.assertRaises(storage.StoreError):
            self.broker.task_history(self.tokens["m"], a["task"], cursor=999)

    def test_read_only_principal_cannot_dispatch_or_mutate(self):
        a = self.lease("a", "alpha")
        count = self.api.patch_count
        view = self.broker.status(self.tokens["r"])
        self.assertEqual(view["eligible"], [])
        self.assertFalse(view["manager_authorized"])
        self.assertIn(a["task"], view["state"]["tasks"])
        self.assertTrue(self.broker.task_history(self.tokens["r"], a["task"])["events"])
        capacity = self.broker.capacity(self.tokens["r"])
        self.assertEqual(capacity["head"], view["head"])
        self.assertEqual(capacity["used_bytes"] + capacity["remaining_bytes"],
                         capacity["limit_bytes"])
        with self.assertRaises(b.AdmissionError):
            self.broker.capacity("x" * 40)
        for action in ("acquire", "renew", "finish", "manager_pass", "sweep",
                       "accept_artifact", "prepare_publication", "resolve_publication"):
            with self.subTest(action=action):
                with self.assertRaisesRegex(b.AdmissionError, "read-only"):
                    self.req("r", "denied", action, {})
        self.assertEqual(count, self.api.patch_count)
        for principal in (
            b.Principal("bad", frozenset({"S000"}), read_only=True),
            b.Principal("bad", frozenset(), maintenance=True, read_only=True),
            b.Principal("bad", frozenset({"S000"}), manager=True, read_only=True),
        ):
            with self.assertRaises(b.AdmissionError):
                b.Credentials([(b.token_digest("z" * 40), principal)])

    def test_slow_history_does_not_block_heartbeat(self):
        a = self.lease("a", "alpha")
        old_head = self.store.read().head
        entered, release = threading.Event(), threading.Event()
        original = self.store._api

        def delay_history(method, endpoint, payload=None):
            # Suspend only the history thread after it pins its immutable tip.
            if (threading.current_thread().name.startswith("history-reader")
                    and method == "GET" and endpoint == "commits/" + old_head):
                if not entered.is_set():
                    entered.set()
                    if not release.wait(timeout=10):
                        raise AssertionError("history release not signaled")
            return original(method, endpoint, payload)

        self.store._api = delay_history
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="history-reader") as reader:
            with ThreadPoolExecutor(max_workers=1) as writer:
                history = reader.submit(self.broker.task_history, self.tokens["r"], a["task"])
                try:
                    self.assertTrue(entered.wait(timeout=5))
                    self.now = 2
                    heartbeat = writer.submit(self.req, "a", "heartbeat", "renew", a)
                    receipt = heartbeat.result(timeout=5)
                    self.assertNotEqual(receipt["head"], old_head)
                finally:
                    release.set()
                result = history.result(timeout=5)
        self.assertEqual(result["head"], old_head)
        self.assertNotIn("renewed", [event["kind"] for event in result["events"]])
        latest = self.broker.task_history(self.tokens["r"], a["task"])
        self.assertIn("renewed", [event["kind"] for event in latest["events"]])



    def test_operator_endpoint_fixed_project_and_no_io_on_invalid_requests(self):
        endpoint = b.OperatorReadEndpoint("wii-golf", self.broker)
        root = "/v3/projects/wii-golf"
        read_auth = "Bearer " + self.tokens["r"]
        original = self.store.read
        calls = []
        def forbidden_read():
            calls.append(True)
            raise AssertionError("invalid request reached store")
        self.store.read = forbidden_read
        try:
            for method, path, auth, expected in (
                ("POST", root + "/status", read_auth, 405),
                ("GET", root + "/status", None, 401),
                ("GET", root + "/status", "Bearer " + "x" * 40, 401),
                ("GET", root + "/status", "Bearer " + self.tokens["m"], 403),
                ("GET", root + "/status", "Bearer " + self.tokens["a"], 403),
                ("GET", "/v3/projects/other/status", read_auth, 404),
                ("GET", root + "/status?x=1", read_auth, 404),
                ("GET", root + "/tasks/%2e%2e/history", read_auth, 404),
                ("GET", root + "/tasks/A/history?limit=0", read_auth, 400),
                ("GET", root + "/tasks/A/history?limit=51", read_auth, 400),
                ("GET", root + "/tasks/A/history?limit=1&limit=2", read_auth, 400),
                ("GET", root + "/tasks/A/history?cursor=-1", read_auth, 400),
                ("GET", root + "/tasks/A/history?cursor=9007199254740992", read_auth, 400),
                ("GET", root + "/tasks/A/history?repo=foreign", read_auth, 400),
                ("GET", root + "/tasks/A/history?limit=%31", read_auth, 400),
                ("GET", root + "/tasks/A/history?", read_auth, 400),
                ("GET", root + "/status\n", read_auth, 400),
                ("GET", root + "/" + "a" * 513, read_auth, 400),
            ):
                with self.subTest(method=method, path=path, expected=expected):
                    status, headers, body = endpoint.handle(method, path, auth)
                    self.assertEqual(status, expected)
                    self.assertEqual(headers["Cache-Control"], "no-store")
                    self.assertEqual(int(headers["Content-Length"]), len(body))
                    self.assertEqual(set(json.loads(body)), {"error"})
                    self.assertNotIn(self.tokens["r"].encode(), body)
            self.assertEqual(calls, [])
        finally:
            self.store.read = original
        self.assertEqual(self.api.patch_count, 1)

    def test_operator_endpoint_status_history_capacity_no_mutation(self):
        lease = self.lease("a", "alpha")
        endpoint = b.OperatorReadEndpoint("wii-golf", self.broker)
        root = "/v3/projects/wii-golf"
        auth = "Bearer " + self.tokens["r"]
        head = self.store.read().head
        patches = self.api.patch_count
        def get(route, expected=200):
            status, headers, body = endpoint.handle("GET", root + route, auth)
            self.assertEqual(status, expected)
            self.assertEqual(headers["Content-Type"], "application/json")
            return json.loads(body)
        view = get("/status")
        self.assertEqual(view["head"], head)
        self.assertEqual(view["task_order"][0], model.MANAGER)
        self.assertEqual(view["eligible"], [])
        self.assertFalse(view["manager_authorized"])
        self.assertEqual(view["state"]["version"], 2)
        task = view["state"]["tasks"][lease["task"]]
        self.assertEqual(task["run"], lease["run_id"])
        self.assertNotIn("objective", task)
        self.assertNotIn("paths", task)
        self.assertEqual(set(task["checkpoint"]), {"head", "evidence"})
        self.assertNotIn("accepted_artifacts", view)
        capacity = get("/capacity")
        self.assertEqual(capacity["head"], head)
        page = get("/tasks/" + lease["task"] + "/history?limit=1")
        self.assertEqual(page["head"], head)
        self.assertEqual(page["next_cursor"], 0)
        for event in page["events"]:
            self.assertEqual(event["task"], lease["task"])
            if event["kind"] == "task_changed":
                self.assertEqual(set(event["data"]["after"]), {"status"})
        page2 = get("/tasks/" + lease["task"] + "/history?cursor=0&limit=1")
        self.assertIsNone(page2["next_cursor"])
        self.assertEqual(page2["events"][0]["data"], {"status": "OPEN"})
        get("/tasks/nonexistent/history", 404)
        get("/tasks/" + lease["task"] + "/history?cursor=999", 409)
        self.now = 121
        preview = get("/status")
        self.assertEqual(preview["state"]["tasks"][lease["task"]]["status"], "OPEN")
        self.assertEqual(preview["state"]["runs"], {})
        self.assertEqual(self.store.read().head, head)
        self.assertEqual(self.api.patch_count, patches)

    def test_operator_endpoint_unavailable_and_oversized_are_sanitized(self):
        endpoint = b.OperatorReadEndpoint("wii-golf", self.broker)
        auth = "Bearer " + self.tokens["r"]
        def fail(token):
            raise RuntimeError("PRIVATE SYNTHETIC DIAGNOSTIC")
        self.broker.capacity = fail
        status, _, body = endpoint.handle("GET", "/v3/projects/wii-golf/capacity", auth)
        self.assertEqual(status, 503)
        self.assertNotIn(b"PRIVATE", body)
        status, _, body = endpoint._reply(200, {"data": "x" * b._READ_LIMIT})
        self.assertEqual(status, 503)
        self.assertEqual(json.loads(body), {"error": "response unavailable"})
        self.assertEqual(self.api.patch_count, 1)



class HotBrokerTests(unittest.TestCase):
    """Exercise real broker admission against disposable persistent roots."""
    def setUp(self):
        self.api = FakeGit()
        self.store = storage.GitHubStore(self.api, "owner/repo", BRANCH)
        self.store.bootstrap_test(BASE, initial(), "seed")
        self.store.initialize_hot(self.store.read(), "hot-init")
        self.now = 1
        self.allow_review = True
        self.tokens = {k: k * 40 for k in ("m", "a", "b", "s", "r")}
        self.credentials = b.Credentials([
            (b.token_digest(self.tokens["m"]), b.Principal("manager", frozenset({"S000"}), True)),
            (b.token_digest(self.tokens["a"]), b.Principal("alpha", frozenset({"S000"}))),
            (b.token_digest(self.tokens["b"]), b.Principal("beta", frozenset({"S000"}))),
            (b.token_digest(self.tokens["s"]), b.Principal("sweeper", frozenset(), False, True)),
            (b.token_digest(self.tokens["r"]), b.Principal("operator-read", frozenset(), read_only=True)),
        ])
        self.reopen()

    def reopen(self):
        self.store = storage.GitHubStore(self.api, "owner/repo", BRANCH)
        self.broker = b.Broker(self.store, self.credentials, hot=True,
                               clock=lambda: self.now,
                               reviewer=lambda *args: self.allow_review)

    def req(self, who, request_id, action, payload=None):
        return self.broker.request(self.tokens[who], request_id, action,
                                   {} if payload is None else payload)

    def claim(self, who, request_id):
        lease = self.req(who, request_id, "acquire")["lease"]
        return {k: lease[k] for k in ("task", "run_id", "fence")}

    def cutover_broker(self, authorize=True):
        return b.Broker(self.store, self.credentials, hot=True, clock=lambda: self.now,
                        reviewer=lambda *args: self.allow_review,
                        cutover_authorizer=lambda *args: authorize)

    def cutover_inputs(self, target, **changes):
        from dataclasses import replace
        from wii_ai_golf.orchestration import cutover as c
        snap = self.store.read_hot()
        phase = model.dispatch_phase(snap.state) or c.PhaseRecord()
        obs = c.Observation(snap.head, snap.state["oversight"]["goal_sha"],
                            "c" * 64, 0, sum(r["status"] == "IN_PROGRESS"
                                             for r in snap.state["runs"].values()),
                            0, 0, True, True, True, True)
        obs = replace(obs, **changes)
        return c.Approval(phase.phase, target, phase.epoch, obs.head,
                          obs.goal, obs.manifest), obs

    def worker_endpoint_request(self, who, action, request_id="worker", payload=None):
        endpoint = b.WorkerEndpoint("wii-golf", self.broker)
        code, _, raw = endpoint.handle(
            "POST", "/v3/projects/wii-golf/worker-v1", "Bearer " + self.tokens[who],
            json.dumps({"request_id": request_id, "action": action,
                        "payload": {} if payload is None else payload}).encode())
        return code, json.loads(raw)

    def activate_worker_queue(self):
        from wii_ai_golf.orchestration import cutover as c
        self.broker = self.cutover_broker()
        for phase in (c.V2_DRAINING, c.BOTH_FROZEN, c.V3_ACTIVE):
            self.broker.transition_cutover(phase, *self.cutover_inputs(phase))
        self.reopen()

    def test_managed_read_v4_is_explicit_and_read_only(self):
        from wii_ai_golf.orchestration import cutover as c
        self.activate_worker_queue()
        self.broker._history_cursor_key = b"k" * 32
        endpoint = b.OperatorReadEndpoint("wii-golf", self.broker)
        root = "/v3/projects/wii-golf"
        auth = "Bearer " + self.tokens["r"]
        def read(path, authorization=auth):
            code, _, raw = endpoint.handle("GET", root + path, authorization)
            return code, json.loads(raw)
        patches = self.api.patch_count
        for path in ("/status", "/read-v2/status", "/read-v3/status",
                     "/read-v3/capacity", "/read-v3/tasks/S000-MANAGER/history"):
            self.assertEqual(read(path)[0], 503)
        code, status = read("/read-v4/status")
        self.assertEqual(code, 200)
        self.assertEqual(status["dispatch"], {"phase": "V3_ACTIVE", "epoch": 1,
                                               "new_work_frozen": False})
        self.assertEqual(status["eligible"], [])
        self.assertFalse(status["manager_authorized"])
        code, capacity = read("/read-v4/capacity")
        self.assertEqual(code, 200)
        self.assertEqual(capacity["wire_version"], 4)
        self.assertEqual(capacity["dispatch"], status["dispatch"])
        code, history = read("/read-v4/tasks/S000-MANAGER/history")
        self.assertEqual(code, 200)
        changed = [e for e in history["events"] if e["kind"] == "dispatch_changed"]
        self.assertTrue(changed)
        self.assertNotIn("manifest", json.dumps(changed))
        self.assertEqual(read("/read-v4/status", "Bearer " + self.tokens["a"])[0], 403)
        self.assertEqual(self.api.patch_count, patches)
        self.broker = self.cutover_broker()
        self.broker.transition_cutover(c.V3_DRAINING, *self.cutover_inputs(
            c.V3_DRAINING, v3_dispatch_revoked=False))
        endpoint = b.OperatorReadEndpoint("wii-golf", self.broker)
        code, status = read("/read-v4/status")
        self.assertEqual(code, 200)
        self.assertTrue(status["dispatch"]["new_work_frozen"])
        self.assertFalse(status["queue_frozen"])

    def worker_v2(self, who, action, request_id, epoch, payload=None):
        endpoint = b.WorkerEndpoint("wii-golf", self.broker, wire_version=2)
        code, _, raw = endpoint.handle(
            "POST", "/v3/projects/wii-golf/worker-v2", "Bearer " + self.tokens[who],
            json.dumps({"request_id": request_id, "action": action,
                        "payload": {} if payload is None else payload,
                        "expected_epoch": epoch}).encode())
        return code, json.loads(raw)

    def test_worker_v2_epoch_admission_and_receipt_binding(self):
        self.activate_worker_queue()
        patches = self.api.patch_count
        for epoch in (3, 2, True, None, "1"):
            code, _ = self.worker_v2("a", "acquire", "epoch-claim", epoch)
            self.assertEqual(code, 403 if epoch == 3 else 400)
        self.assertEqual(self.api.patch_count, patches)
        code, claim = self.worker_v2("a", "acquire", "epoch-claim", 1)
        self.assertEqual(code, 200)
        lease = {k: claim["lease"][k] for k in ("task", "run_id", "fence")}
        patches = self.api.patch_count
        for action, payload in (
                ("renew", lease),
                ("finish", {**lease, "outcome": "OPEN", "progress": progress()}),
                ("manager_pass", {}), ("context", {})):
            self.assertEqual(self.worker_v2("a", action, "stale-" + action, 3, payload)[0], 403)
        self.assertEqual(self.api.patch_count, patches)
        receipt = {"action": "acquire", "payload": {}}
        self.assertEqual(self.worker_v2("a", "receipt", "epoch-claim", 3, receipt)[0], 403)
        code, recovered = self.worker_v2("a", "receipt", "epoch-claim", 1, receipt)
        self.assertEqual(code, 200)
        self.assertTrue(recovered["found"])
        self.assertEqual(recovered["lease"], claim["lease"])
        self.assertEqual(self.api.patch_count, patches)
        self.assertEqual(self.worker_v2("a", "renew", "epoch-renew", 1, lease)[0], 200)

    def test_worker_v2_old_receipt_after_rollback_and_reactivation(self):
        from wii_ai_golf.orchestration import cutover as c
        self.activate_worker_queue()
        code, claim = self.worker_v2("a", "acquire", "old-epoch", 1)
        self.assertEqual(code, 200)
        lease = {k: claim["lease"][k] for k in ("task", "run_id", "fence")}
        self.broker = self.cutover_broker()
        self.broker.transition_cutover(c.V3_DRAINING, *self.cutover_inputs(
            c.V3_DRAINING, v3_dispatch_revoked=False))
        self.assertEqual(self.worker_v2("a", "finish", "drain", 1,
            {**lease, "outcome": "OPEN", "progress": progress()})[0], 200)
        for phase in (c.ROLLBACK_FROZEN, c.V2_ACTIVE, c.V2_DRAINING,
                      c.BOTH_FROZEN, c.V3_ACTIVE):
            self.broker.transition_cutover(phase, *self.cutover_inputs(phase))
        self.reopen()
        self.assertEqual(model.dispatch_phase(self.store.read_hot().state).epoch, 3)
        patches = self.api.patch_count
        self.assertEqual(self.worker_v2("a", "acquire", "late-old-epoch", 1)[0], 403)
        code, historical = self.worker_v2("a", "receipt", "old-epoch", 1,
                                          {"action": "acquire", "payload": {}})
        self.assertEqual(code, 200)
        self.assertTrue(historical["found"])
        self.assertFalse(historical["lease"]["active"])
        self.assertEqual(self.api.patch_count, patches)
        code, fresh = self.worker_v2("a", "acquire", "new-epoch", 3)
        self.assertEqual(code, 200)
        self.assertTrue(fresh["lease"]["active"])

    def test_worker_endpoint_claim_resume_finish_and_replay(self):
        self.activate_worker_queue()
        code, idle = self.worker_endpoint_request("m", "context")
        self.assertEqual(code, 200)
        self.assertTrue(idle["idle"])
        code, claim = self.worker_endpoint_request("m", "acquire", "manager-auto")
        self.assertEqual(code, 200)
        self.assertEqual(claim["lease"]["task"], model.MANAGER)
        code, context = self.worker_endpoint_request("m", "context")
        self.assertEqual(code, 200)
        self.assertIn("queue", context)
        self.assertIn("checkpoint", context["task"])
        self.assertTrue(context["history"])
        self.assertEqual(context["lease"], claim["lease"])
        code, claim = self.worker_endpoint_request("a", "acquire", "worker-auto")
        self.assertEqual(code, 200)
        lease = {k: claim["lease"][k] for k in ("task", "run_id", "fence")}
        self.reopen()
        code, context = self.worker_endpoint_request("a", "context")
        self.assertEqual(code, 200)
        self.assertEqual(context["lease"], claim["lease"])
        self.assertNotIn("queue", context)
        self.assertEqual(self.worker_endpoint_request("b", "context", payload=lease)[0], 403)
        self.assertEqual(self.worker_endpoint_request("b", "renew", payload=lease)[0], 403)
        self.now += 1
        self.assertEqual(self.worker_endpoint_request("a", "renew", "heartbeat", lease)[0], 200)
        self.assertEqual(self.worker_endpoint_request("a", "finish", "done",
                         {**lease, "outcome": "CLOSED", "progress": progress()})[0], 200)
        patches = self.api.patch_count
        code, replay = self.worker_endpoint_request("a", "acquire", "worker-auto")
        self.assertEqual(code, 200)
        self.assertTrue(replay["replayed"])
        self.assertFalse(replay["lease"]["active"])
        self.assertEqual(patches, self.api.patch_count)

    def test_worker_receipt_reconciles_without_issuing_new_work(self):
        self.activate_worker_queue()
        payload = {"action": "acquire", "payload": {}}
        patches = self.api.patch_count
        code, missing = self.worker_endpoint_request("a", "receipt", "claim-id", payload)
        self.assertEqual(code, 200)
        self.assertFalse(missing["found"])
        self.assertEqual(self.api.patch_count, patches)
        code, claim = self.worker_endpoint_request("a", "acquire", "claim-id")
        self.assertEqual(code, 200)
        self.reopen()
        patches = self.api.patch_count
        code, receipt = self.worker_endpoint_request("a", "receipt", "claim-id", payload)
        self.assertEqual(code, 200)
        self.assertTrue(receipt["found"])
        self.assertTrue(receipt["replayed"])
        self.assertEqual(receipt["lease"], claim["lease"])
        code, other = self.worker_endpoint_request("b", "receipt", "claim-id", payload)
        self.assertEqual(code, 200)
        self.assertFalse(other["found"])
        self.assertEqual(self.worker_endpoint_request(
            "a", "receipt", "claim-id", {"action": "acquire", "payload": {"changed": True}})[0], 403)
        self.assertEqual(self.worker_endpoint_request(
            "a", "receipt", "claim-id", {"action": "sweep", "payload": {}})[0], 403)
        self.now = claim["lease"]["expires"]
        code, expired = self.worker_endpoint_request("a", "receipt", "claim-id", payload)
        self.assertEqual(code, 200)
        self.assertFalse(expired["lease"]["active"])
        self.assertEqual(self.api.patch_count, patches)

    def test_worker_endpoint_denies_legacy_frozen_and_maintenance(self):
        from wii_ai_golf.orchestration import cutover as c
        patches = self.api.patch_count
        self.assertEqual(self.worker_endpoint_request("a", "acquire")[0], 403)
        self.assertEqual(self.worker_endpoint_request("a", "context")[0], 403)
        self.assertEqual(self.api.patch_count, patches)
        self.broker = self.cutover_broker()
        self.broker.transition_cutover(c.V2_DRAINING, *self.cutover_inputs(c.V2_DRAINING))
        patches = self.api.patch_count
        self.assertEqual(self.worker_endpoint_request("a", "acquire")[0], 403)
        self.assertEqual(self.worker_endpoint_request("s", "acquire")[0], 403)
        self.assertEqual(self.worker_endpoint_request("r", "acquire")[0], 403)
        for action in ("sweep", "transition_cutover", "dispatch_publication",
                       "prepare_publication", "accept_artifact", "resolve_publication"):
            self.assertEqual(self.worker_endpoint_request("a", action)[0], 400)
        self.assertEqual(self.api.patch_count, patches)

    def test_worker_endpoint_strict_wire_and_no_secret_echo(self):
        self.activate_worker_queue()
        endpoint = b.WorkerEndpoint("wii-golf", self.broker)
        target = "/v3/projects/wii-golf/worker-v1"
        auth = "Bearer " + self.tokens["a"]
        valid = b'{"request_id":"x","action":"acquire","payload":{}}'
        cases = [
            ("GET", target, auth, valid, 405),
            ("POST", target + "?x", auth, valid, 404),
            ("POST", target, "Bearer " + "x"*40, valid, 401),
            ("POST", target, auth, b"x"*65537, 413),
            ("POST", target, auth, b"\\xff", 400),
            ("POST", target, auth, b'{"request_id":"x","request_id":"y","action":"acquire","payload":{}}', 400),
            ("POST", target, auth, b'{"request_id":"x","action":"acquire","payload":{"now":NaN}}', 400),
            ("POST", target, auth, b'{"request_id":"x","action":"acquire","payload":{},"role":"S000"}', 400),
        ]
        patches = self.api.patch_count
        for method, route, header, raw, expected in cases:
            code, _, output = endpoint.handle(method, route, header, raw)
            self.assertEqual(code, expected)
            self.assertNotIn(self.tokens["a"].encode(), output)
        self.assertEqual(self.api.patch_count, patches)

    def test_supervised_private_production_cutover_keeps_worker_effects_disabled(self):
        from dataclasses import replace
        from wii_ai_golf.orchestration import cutover as c
        from test_v3_github_store import PrivateProductionGit, inert_seed
        self.api = PrivateProductionGit()
        pins = []
        def authorize(*args):
            pins.append(args)
            return True
        self.store = storage.GitHubStore(self.api, "owner/repo", storage.STATE_REF,
            production_repository_id=123, production_authorizer=authorize)
        self.store.bootstrap_production(BASE, inert_seed(), "prod-seed")
        self.store.initialize_hot(self.store.read(), "hot-prod")
        self.broker = self.cutover_broker()
        self.broker.transition_cutover(c.V2_DRAINING, *self.cutover_inputs(c.V2_DRAINING))
        count = self.api.patch_count
        with self.assertRaises(b.AdmissionError):
            self.broker.transition_cutover(c.BOTH_FROZEN, *self.cutover_inputs(
                c.BOTH_FROZEN, v2_pending=None))
        self.assertEqual(self.api.patch_count, count)
        self.api.lose_response = True
        receipt = self.broker.transition_cutover(c.BOTH_FROZEN,
                                                *self.cutover_inputs(c.BOTH_FROZEN))
        self.assertTrue(receipt.replayed)
        plan = {"evidence_sha256": "e"*64,
                "holds": {"V2-a": "RETAIN", "V2-b": "RETAIN"}, "open": {}}
        approval, obs = self.cutover_inputs(c.V3_ACTIVE)
        obs = replace(obs, manifest=model.activation_plan_digest(plan))
        approval = replace(approval, manifest=obs.manifest)
        self.broker.transition_cutover(c.V3_ACTIVE, approval, obs, plan=plan)
        snap = self.store.read_hot()
        self.assertEqual(model.dispatch_phase(snap.state).phase, c.V3_ACTIVE)
        self.assertEqual(snap.state["holds"], inert_seed()["holds"])
        self.assertEqual(snap.state["tasks"][model.MANAGER]["status"], "OPEN")
        self.assertEqual(self.broker.status(self.tokens["m"])["eligible"], [])
        count = self.api.patch_count
        with self.assertRaises(b.AdmissionError):
            self.req("m", "forbidden", "acquire")
        with self.assertRaises(b.AdmissionError):
            self.broker.worker_context(self.tokens["m"], {})
        with self.assertRaises(b.AdmissionError):
            self.broker.worker_receipt(self.tokens["m"], "forbidden", "acquire", {})
        with self.assertRaises(b.AdmissionError):
            self.broker.dispatch_publication(self.tokens["s"], "forbidden", None)
        with self.assertRaises(b.AdmissionError):
            self.broker.cancel_publication_dispatch(self.tokens["s"], "forbidden")
        self.assertEqual(self.api.patch_count, count)
        self.assertEqual([p[3] for p in pins],
                         ["bootstrap", "initialize-hot", "cutover", "cutover", "cutover"])
        for target in (c.V3_DRAINING, c.ROLLBACK_FROZEN, c.V2_ACTIVE):
            self.broker.transition_cutover(target, *self.cutover_inputs(target))
        self.assertEqual(model.dispatch_phase(self.store.read_hot().state).epoch, 2)

    def test_shadow_activation_transfers_only_reviewed_holds(self):
        from wii_ai_golf.orchestration import cutover as c
        from dataclasses import replace
        self.api = FakeGit()
        self.store = storage.GitHubStore(self.api, "owner/repo", BRANCH)
        seed = initial()
        for row in seed["tasks"].values():
            row["status"] = "BLOCKED"
        seed["holds"] = { "V2-" + k: {"paths": row["paths"], "resources": row["resources"]}
                          for k, row in seed["tasks"].items() if k != model.MANAGER}
        self.store.bootstrap_test(BASE, seed, "shadow")
        self.store.initialize_hot(self.store.read(), "hot-init")
        self.broker = self.cutover_broker()
        for phase in (c.V2_DRAINING, c.BOTH_FROZEN):
            self.broker.transition_cutover(phase, *self.cutover_inputs(phase))
        plan = {"evidence_sha256": "e"*64,
                "holds": {"V2-a": "TRANSFER", "V2-b": "RETAIN"},
                "open": {"a": {"priority": 1, "dependencies": []}}}
        approval, obs = self.cutover_inputs(c.V3_ACTIVE)
        obs = replace(obs, manifest=model.activation_plan_digest(plan))
        approval = replace(approval, manifest=obs.manifest)
        patches = self.api.patch_count
        with self.assertRaises(model.LeaseError):
            self.broker.transition_cutover(c.V3_ACTIVE, approval, obs)
        for modified in (
                {**plan, "holds": {"V2-a": "TRANSFER"}},
                {**plan, "holds": {"V2-a": "TRANSFER", "V2-b": "TRANSFER"}},
                {**plan, "open": {"a": {"priority": 1, "dependencies": ["b"]}}}):
            with self.assertRaises(model.LeaseError):
                self.broker.transition_cutover(c.V3_ACTIVE, approval, obs, plan=modified)
            pin = model.activation_plan_digest(modified)
            with self.assertRaises(model.LeaseError):
                self.broker.transition_cutover(c.V3_ACTIVE, replace(approval, manifest=pin),
                                               replace(obs, manifest=pin), plan=modified)
        self.assertEqual(self.api.patch_count, patches)
        self.broker.transition_cutover(c.V3_ACTIVE, approval, obs, plan=plan)
        self.reopen()
        snap = self.store.read_hot()
        self.assertEqual(snap.state["holds"], {"V2-b": seed["holds"]["V2-b"]})
        self.assertEqual(snap.state["tasks"]["b"]["status"], "BLOCKED")
        self.assertEqual(snap.state["tasks"]["a"]["priority"], 1)
        self.assertEqual(self.claim("m", "manager-shadow")["task"], model.MANAGER)
        self.assertEqual(self.claim("a", "worker-shadow")["task"], "a")
        events = self.store.hot_task_history(snap, model.MANAGER, limit=50)["events"]
        transferred = [e["data"] for e in events if e["kind"] == "holds_transferred"]
        self.assertEqual(transferred, [{"removed": {"V2-a": seed["holds"]["V2-a"]},
                                        "manifest": obs.manifest}])

    def test_cutover_persists_freeze_restart_and_reopens_only_after_activation(self):
        from wii_ai_golf.orchestration import cutover as c
        self.broker = self.cutover_broker()
        for phase in (c.V2_DRAINING, c.BOTH_FROZEN):
            self.broker.transition_cutover(phase, *self.cutover_inputs(phase))
            self.reopen()
            self.assertEqual(model.dispatch_phase(self.store.read_hot().state).phase, phase)
            self.assertEqual(self.broker.status(self.tokens["m"])["eligible"], [])
            patches = self.api.patch_count
            with self.assertRaises(b.AdmissionError):
                self.req("m", "frozen-" + phase, "acquire")
            self.assertEqual(self.api.patch_count, patches)
            self.broker = self.cutover_broker()
        self.broker.transition_cutover(c.V3_ACTIVE, *self.cutover_inputs(c.V3_ACTIVE))
        self.reopen()
        manager = self.claim("m", "activated")
        self.assertEqual(manager["task"], model.MANAGER)
        snap = self.store.read_hot()
        page = self.store.hot_task_history(snap, model.MANAGER, limit=50)
        transitions = [e["data"]["after"]["phase"] for e in page["events"]
                       if e["kind"] == "dispatch_changed"]
        self.assertEqual(transitions, [c.V3_ACTIVE, c.BOTH_FROZEN, c.V2_DRAINING])

    def test_cutover_denies_worker_approval_and_stale_snapshot(self):
        from dataclasses import replace
        from wii_ai_golf.orchestration import cutover as c
        approval, obs = self.cutover_inputs(c.V2_DRAINING)
        patches = self.api.patch_count
        with self.assertRaises(b.AdmissionError):
            self.req("s", "unauthorized", "transition_cutover", {})
        with self.assertRaises(b.AdmissionError):
            self.broker.transition_cutover(c.V2_DRAINING, approval, obs)
        with self.assertRaises(b.AdmissionError):
            self.cutover_broker(False).transition_cutover(c.V2_DRAINING, approval, obs)
        with self.assertRaises(b.AdmissionError):
            self.cutover_broker().transition_cutover(
                c.V2_DRAINING, replace(approval, head="d"*40), obs)
        with self.assertRaises(model.LeaseError):
            self.cutover_broker().transition_cutover(
                c.V2_DRAINING, approval, replace(obs, v3_active=1))
        self.assertEqual(self.api.patch_count, patches)

    def test_cutover_rollback_drains_active_leases_and_preserves_replay(self):
        from wii_ai_golf.orchestration import cutover as c
        self.broker = self.cutover_broker()
        for phase in (c.V2_DRAINING, c.BOTH_FROZEN, c.V3_ACTIVE):
            self.broker.transition_cutover(phase, *self.cutover_inputs(phase))
        manager = self.claim("m", "manager")
        specialist = self.claim("a", "specialist")
        self.broker.transition_cutover(c.V3_DRAINING,
                                      *self.cutover_inputs(c.V3_DRAINING,
                                                           v3_dispatch_revoked=False))
        self.reopen()
        self.assertEqual(self.broker.status(self.tokens["m"])["eligible"], [])
        with self.assertRaises(b.AdmissionError):
            self.req("b", "new-claim", "acquire")
        with self.assertRaises(b.AdmissionError):
            self.req("m", "manager-mutation", "manager_pass", {})
        with self.assertRaises(b.AdmissionError):
            self.req("a", "artifact", "accept_artifact", {})
        with self.assertRaises(b.AdmissionError):
            self.cutover_broker().transition_cutover(c.ROLLBACK_FROZEN,
                                                     *self.cutover_inputs(c.ROLLBACK_FROZEN))
        self.req("m", "drain-manager", "finish", {**manager, "outcome": "OPEN",
                                                 "progress": progress()})
        self.req("a", "drain-worker", "finish", {**specialist, "outcome": "CLOSED",
                                                 "progress": progress()})
        self.broker = self.cutover_broker()
        for phase in (c.ROLLBACK_FROZEN, c.V2_ACTIVE):
            self.broker.transition_cutover(phase, *self.cutover_inputs(phase))
        self.reopen()
        self.assertEqual(model.dispatch_phase(self.store.read_hot().state).epoch, 2)
        patches = self.api.patch_count
        replay = self.req("a", "specialist", "acquire")
        self.assertTrue(replay["replayed"])
        self.assertFalse(replay["lease"]["active"])
        self.assertEqual(self.api.patch_count, patches)

    def test_managed_dispatch_cannot_be_silently_removed_or_reported_healthy(self):
        from wii_ai_golf.orchestration import cutover as c
        self.cutover_broker().transition_cutover(c.V2_DRAINING,
                                                 *self.cutover_inputs(c.V2_DRAINING))
        snap = self.store.read_hot()
        def strip(state, cold_exists):
            state.pop("dispatch")
            state["revision"] += 1
            return state
        patches = self.api.patch_count
        with self.assertRaises(storage.StoreError):
            self.store.publish_hot(snap, "ordinary-operation", "d"*64, strip)
        self.assertEqual(self.api.patch_count, patches)
        endpoint = b.OperatorReadEndpoint("wii-golf", self.broker)
        code, _, _ = endpoint.handle("GET", "/v3/projects/wii-golf/read-v3/status",
                                     "Bearer " + self.tokens["r"])
        self.assertEqual(code, 503)

    def test_reopen_terminal_replay_and_conflicting_request(self):
        a = self.claim("a", "claim")
        self.now = 121
        self.req("s", "expire", "sweep")
        self.reopen()
        self.assertNotIn(a["run_id"], self.store.read_hot().state["runs"])
        patches = self.api.patch_count
        replay = self.req("a", "claim", "acquire")
        self.assertTrue(replay["replayed"])
        self.assertFalse(replay["lease"]["active"])
        self.assertEqual(replay["lease"]["fence"], a["fence"])
        self.assertEqual(self.api.patch_count, patches)
        with self.assertRaises(b.AdmissionError):
            self.req("a", "claim", "sweep")
        with self.assertRaises(model.LeaseError):
            self.req("a", "late", "renew", a)
        next_lease = self.claim("b", "next")
        self.assertEqual(next_lease["task"], a["task"])
        self.assertEqual(next_lease["fence"], a["fence"] + 1)

    def test_fenced_review_and_manager_pass_share_admission(self):
        manager = self.claim("m", "manager")
        self.assertEqual(manager["task"], model.MANAGER)
        a = self.claim("a", "alpha")
        with self.assertRaises(b.AdmissionError):
            self.req("b", "steal", "renew", a)
        self.now = 2
        self.req("a", "heartbeat", "renew", a)
        self.allow_review = False
        patches = self.api.patch_count
        with self.assertRaises(b.AdmissionError):
            self.req("a", "finish", "finish", {**a, "outcome": "CLOSED",
                                                "progress": progress()})
        self.assertEqual(self.api.patch_count, patches)
        self.allow_review = True
        revision = self.store.read_hot().state["revision"]
        self.req("m", "review", "manager_pass", {**manager,
                 "observed_revision": revision, "progress": progress()})
        self.req("a", "finish", "finish", {**a, "outcome": "CLOSED",
                                            "progress": progress()})
        self.reopen()
        self.assertTrue(self.req("a", "finish", "finish", {**a,
                     "outcome": "CLOSED", "progress": progress()})["replayed"])
        self.assertEqual(self.store.read_hot().state["tasks"][a["task"]]["status"], "CLOSED")

    def test_malformed_journal_requests_and_read_only_fail_before_mutation(self):
        patches = self.api.patch_count
        for action in ("accept_artifact", "prepare_publication", "resolve_publication"):
            with self.assertRaises(b.AdmissionError):
                self.req("a", "unsupported", action)
        with self.assertRaises(b.AdmissionError):
            self.req("r", "denied", "acquire")
        view = self.broker.status(self.tokens["r"])
        self.assertEqual(view["state"]["version"], 3)
        self.assertEqual(view["eligible"], [])
        self.assertEqual(view["task_order"][0], model.MANAGER)
        endpoint = b.OperatorReadEndpoint("wii-golf", self.broker)
        for route in ("status", "capacity", "tasks/a/history"):
            code, _, body = endpoint.handle("GET", "/v3/projects/wii-golf/" + route,
                                            "Bearer " + self.tokens["r"])
            self.assertEqual(code, 503)
            self.assertEqual(json.loads(body), {"error": "response unavailable"})
        self.assertEqual(self.api.patch_count, patches)

    def test_full_ledger_broker_receipt_replay_after_hot_conversion(self):
        api = FakeGit()
        full_store = storage.GitHubStore(api, "owner/repo", BRANCH)
        full_store.bootstrap_test(BASE, initial(), "seed")
        full = b.Broker(full_store, self.credentials, clock=lambda: self.now,
                        reviewer=lambda *args: True)
        claimed = full.request(self.tokens["a"], "legacy", "acquire", {})
        lease = {k: claimed["lease"][k] for k in ("task", "run_id", "fence")}
        full.request(self.tokens["a"], "release", "finish",
                     {**lease, "outcome": "OPEN", "progress": progress()})
        full_store.initialize_hot(full_store.read(), "hot-convert")
        hot = b.Broker(full_store, self.credentials, hot=True,
                       clock=lambda: self.now, reviewer=lambda *args: True)
        count = api.patch_count
        replay = hot.request(self.tokens["a"], "legacy", "acquire", {})
        self.assertTrue(replay["replayed"])
        self.assertFalse(replay["lease"]["active"])
        self.assertEqual(replay["revision"], claimed["revision"])
        self.assertEqual(api.patch_count, count)
        with self.assertRaises(b.AdmissionError):
            hot.request(self.tokens["a"], "legacy", "sweep", {})

    def test_read_v2_pinned_history_across_append_restart_and_tamper(self):
        key = b"k" * 32
        self.broker = b.Broker(self.store, self.credentials, hot=True,
                               clock=lambda: self.now, history_cursor_key=key)
        endpoint = b.OperatorReadEndpoint("wii-golf", self.broker)
        auth = "Bearer " + self.tokens["r"]
        prefix = "/v3/projects/wii-golf/read-v2"
        a = self.claim("a", "claim")
        path = prefix + "/tasks/" + a["task"] + "/history"
        code, _, body = endpoint.handle("GET", path + "?limit=1", auth)
        self.assertEqual(code, 200)
        first = json.loads(body)
        self.assertEqual(first["wire_version"], 2)
        self.assertEqual(first["events"][0]["kind"], "claimed")
        cursor = first["next_cursor"]
        self.assertIsInstance(cursor, str)
        self.now = 2
        self.req("a", "heartbeat", "renew", a)
        fresh = storage.GitHubStore(self.api, "owner/repo", BRANCH)
        other = b.Broker(fresh, self.credentials, hot=True, clock=lambda: self.now,
                         history_cursor_key=key)
        endpoint = b.OperatorReadEndpoint("wii-golf", other)
        code, _, body = endpoint.handle("GET", path + "?limit=50&cursor=" + cursor, auth)
        self.assertEqual(code, 200)
        rest = json.loads(body)
        self.assertEqual(rest["head"], first["head"])
        self.assertEqual(rest["event_count"], first["event_count"])
        self.assertEqual([e["sequence"] for e in first["events"] + rest["events"]],
                         list(range(first["event_count"], 0, -1)))
        self.assertIsNone(rest["next_cursor"])
        code, _, body = endpoint.handle("GET", path, auth)
        self.assertEqual(code, 200)
        self.assertGreater(json.loads(body)["event_count"], first["event_count"])
        tampered = cursor[:-1] + ("0" if cursor[-1] != "0" else "1")
        self.assertEqual(endpoint.handle("GET", path + "?cursor=" + tampered, auth)[0], 409)
        self.assertEqual(endpoint.handle("GET", prefix + "/tasks/b/history?cursor=" + cursor,
                                         auth)[0], 409)
        other_project = b.OperatorReadEndpoint("other", other)
        self.assertEqual(other_project.handle("GET",
                         "/v3/projects/other/read-v2/tasks/" + a["task"] +
                         "/history?cursor=" + cursor, auth)[0], 409)
        self.now = 3601
        self.assertEqual(endpoint.handle("GET", path + "?cursor=" + cursor, auth)[0], 409)
        self.assertEqual(endpoint.handle("GET", path, auth)[0], 200)
        self.assertEqual(endpoint.handle("GET", path, "Bearer " + self.tokens["a"])[0], 403)

    def test_read_v2_status_explicitly_unavailable_capacity_and_publication(self):
        endpoint = b.OperatorReadEndpoint("wii-golf", self.broker)
        auth = "Bearer " + self.tokens["r"]
        prefix = "/v3/projects/wii-golf/read-v2"
        count = self.api.patch_count
        code, _, body = endpoint.handle("GET", prefix + "/status", auth)
        self.assertEqual(code, 200)
        status = json.loads(body)
        self.assertEqual(status["wire_version"], 2)
        self.assertEqual(status["state"]["version"], 3)
        self.assertEqual(status["task_order"][0], model.MANAGER)
        self.assertFalse(status["publication_supported"])
        self.assertNotIn("publication_pending", status)
        self.assertEqual(endpoint.handle("GET", prefix + "/capacity", auth)[0], 503)
        self.assertEqual(endpoint.handle("GET", prefix + "/tasks/a/history", auth)[0], 503)
        self.assertEqual(self.api.patch_count, count)

    def test_lost_response_replay_is_pinned_and_does_not_regrant(self):
        self.api.lose_response = True
        first = self.req("a", "claim", "acquire")
        self.assertTrue(first["lease"]["active"])
        self.reopen()
        self.now = first["lease"]["expires"]
        patches = self.api.patch_count
        second = self.req("a", "claim", "acquire")
        self.assertTrue(second["replayed"])
        self.assertFalse(second["lease"]["active"])
        self.assertEqual(self.api.patch_count, patches)


if __name__ == "__main__":
    unittest.main()
