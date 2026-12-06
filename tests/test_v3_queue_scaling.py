"""Synthetic invariants; no performance thresholds or production access."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import benchmark_v3_queue as bench
from wii_ai_golf.orchestration import state as model


class QueueScalingTests(unittest.TestCase):
    def test_fixed_workload_counts_and_hold_preservation(self):
        for n in bench.SIZES:
            with self.subTest(workers=n):
                row = bench.run_workload(n)
                self.assertEqual(row["peak_active"], n)
                self.assertEqual(row["holds"], bench.HOLD_COUNT)
                self.assertEqual(row["archived_runs"], n + 1)
                self.assertEqual(row["counts"], {
                    "manager_acquire": 1, "manager_pass": 1, "dispatch": n,
                    "acquire": n, "renew": n, "finish": n, "compact": n + 1})
                self.assertTrue(all(v >= 0 for v in row["cpu_ms"].values()))

    def test_fences_and_conflicting_reservations(self):
        s = bench.fixture()
        holds = copy.deepcopy(s["holds"])
        s, f = model.acquire(s, model.MANAGER, "mgr", "S000", 1,
                             cold_run_exists=lambda _: False)
        bad = bench.make_task(0, historical=True)
        original = copy.deepcopy(s)
        with self.assertRaises(model.LeaseError):
            model.manager_pass(s, "mgr", f, 2, s["revision"], bench.progress(),
                               additions={"overlap": bad})
        self.assertEqual(s, original)
        s = model.manager_pass(s, "mgr", f, 2, s["revision"], bench.progress(),
                               additions={"worker": bench.make_task(0)})
        s, first = model.acquire(s, "worker", "r1", "S001", 3,
                                 cold_run_exists=lambda _: False)
        expiry = s["runs"]["r1"]["expires"]
        with self.assertRaises(model.LeaseError):
            model.acquire(s, "worker", "duplicate", "S001", 4,
                          cold_run_exists=lambda _: False)
        with self.assertRaises(model.LeaseError):
            model.renew(s, "worker", "r1", first + 1, 4)
        s = model.renew(s, "worker", "r1", first, 4, bench.progress("durable"))
        expiry = s["runs"]["r1"]["expires"]
        s = model.sweep(s, expiry)
        s, cold = model.compact_hot(s)
        self.assertEqual(cold["r1"]["outcome"], "EXPIRED")
        with self.assertRaises(model.LeaseError):
            model.acquire(s, "worker", "r1", "S001", expiry,
                          cold_run_exists=lambda run: run in cold)
        s, second = model.acquire(s, "worker", "r2", "S001", expiry,
                                  cold_run_exists=lambda run: run in cold)
        self.assertEqual(second, first + 1)
        self.assertEqual(s["tasks"]["worker"]["checkpoint"], bench.progress("durable"))
        with self.assertRaises(model.LeaseError):
            model.finish(s, "worker", "r1", first, expiry, "CLOSED", bench.progress())
        self.assertEqual(s["holds"], holds)

    def test_bounded_workload_and_network_estimate(self):
        for invalid in (0, 2, 25, True, -1, "6"):
            with self.assertRaises(ValueError):
                bench.run_workload(invalid)
        samples = [bench.run_workload(1) for _ in range(3)]
        report = bench.summarize(samples, 25)
        self.assertEqual(report["hypothetical_serial_network_ms"],
                         {"assumed_ms_per_mutation": 25, "mutations": 5,
                          "additional_ms": 125})
        self.assertEqual(report["repetitions"], 3)
        altered = copy.deepcopy(samples)
        altered[1]["counts"]["renew"] = 2
        with self.assertRaises(ValueError):
            bench.summarize(altered, 25)
        with self.assertRaises(ValueError):
            bench.summarize([], 25)


if __name__ == "__main__":
    unittest.main()
