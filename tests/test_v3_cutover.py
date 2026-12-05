import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from wii_ai_golf.orchestration import cutover as c


def evidence(record, target, **changes):
    obs = c.Observation("a" * 40, "b" * 40, "c" * 64, 0, 0, 0, 0,
                        True, True, True, True)
    obs = replace(obs, **changes)
    approval = c.Approval(record.phase, target, record.epoch,
                          obs.head, obs.goal, obs.manifest)
    return approval, obs


def advance(record, target, **changes):
    return c.transition(record, target, *evidence(record, target, **changes))


class CutoverTests(unittest.TestCase):
    def test_forward_and_rollback(self):
        s = c.PhaseRecord()
        for target, epoch in [
            (c.V2_DRAINING, 0), (c.BOTH_FROZEN, 0), (c.V3_ACTIVE, 1),
            (c.V3_DRAINING, 1), (c.ROLLBACK_FROZEN, 1), (c.V2_ACTIVE, 2),
        ]:
            s = advance(s, target)
            self.assertEqual((s.phase, s.epoch), (target, epoch))
            self.assertFalse(c.allows(s, "v2", "acquire") and
                             c.allows(s, "v3", "acquire"))
        self.assertTrue(c.allows(s, "v2", "acquire"))

    def test_abort_before_activation_allocates_new_epoch(self):
        s = advance(c.PhaseRecord(), c.V2_DRAINING)
        s = advance(s, c.BOTH_FROZEN)
        s = advance(s, c.ROLLBACK_FROZEN)
        self.assertEqual(advance(s, c.V2_ACTIVE).epoch, 2)

    def test_drain_preserves_finish_not_new_effects(self):
        s = advance(c.PhaseRecord(), c.V2_DRAINING, v2_active=2, v2_pending=1,
                    v2_dispatch_revoked=False)
        for op in ("renew", "finish", "sweep", "cancel_publication", "resolve_publication"):
            self.assertTrue(c.allows(s, "v2", op))
            self.assertFalse(c.allows(s, "v3", op))
        for op in ("acquire", "manager_pass", "accept_artifact",
                   "prepare_publication", "dispatch_publication"):
            self.assertFalse(c.allows(s, "v2", op))
            self.assertFalse(c.allows(s, "v3", op))

    def test_freeze_rejects_unsettled_work_or_unknown_effect(self):
        s = advance(c.PhaseRecord(), c.V2_DRAINING)
        for changes in ({"v2_active": 1}, {"v3_active": 1}, {"v2_pending": None},
                        {"v3_pending": 1}, {"v2_dispatch_revoked": False},
                        {"v3_dispatch_revoked": False}, {"v2_new_work_disabled": False},
                        {"v3_new_work_disabled": False}, {"v2_active": True}):
            with self.subTest(changes=changes), self.assertRaises(c.CutoverError):
                advance(s, c.BOTH_FROZEN, **changes)

    def test_wrong_head_goal_manifest_epoch_or_action(self):
        s = c.PhaseRecord()
        a, o = evidence(s, c.V2_DRAINING)
        for changes in ({"head": "d"*40}, {"goal": "d"*40}, {"manifest": "d"*64},
                        {"epoch": 1}, {"epoch": False}, {"target": c.V3_ACTIVE},
                        {"source": c.V3_ACTIVE}):
            with self.subTest(changes=changes), self.assertRaises(c.CutoverError):
                c.transition(s, c.V2_DRAINING, replace(a, **changes), o)

    def test_no_direct_activation_or_old_approval_replay(self):
        s = c.PhaseRecord()
        with self.assertRaises(c.CutoverError):
            advance(s, c.V3_ACTIVE)
        a, o = evidence(s, c.V2_DRAINING)
        s = c.transition(s, c.V2_DRAINING, a, o)
        with self.assertRaises(c.CutoverError):
            c.transition(s, c.V2_DRAINING, a, o)

    def test_rollback_rejects_unsettled_effect(self):
        s = advance(advance(advance(c.PhaseRecord(), c.V2_DRAINING),
                            c.BOTH_FROZEN), c.V3_ACTIVE)
        s = advance(s, c.V3_DRAINING, v3_active=1, v3_pending=None,
                    v3_dispatch_revoked=False)
        self.assertTrue(c.allows(s, "v3", "finish"))
        self.assertFalse(c.allows(s, "v3", "dispatch_publication"))
        with self.assertRaises(c.CutoverError):
            advance(s, c.ROLLBACK_FROZEN, v3_pending=None)

    def test_invalid_records_fail_closed(self):
        for s in (c.PhaseRecord("UNKNOWN"), c.PhaseRecord(c.V3_ACTIVE, 0, "a"*64),
                  c.PhaseRecord(c.V2_ACTIVE, True), c.PhaseRecord(c.BOTH_FROZEN)):
            with self.subTest(record=s), self.assertRaises(c.CutoverError):
                c.allows(s, "v3", "acquire")
        with self.assertRaises(c.CutoverError):
            c.allows(c.PhaseRecord(), "v2", "unknown")


if __name__ == "__main__":
    unittest.main()
