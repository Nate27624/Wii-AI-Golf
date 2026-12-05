"""Offline structural checks for the initial staged V3 knowledge seed.

These checks are not semantic review, operator goal approval or fenced publication.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("ONBOARDING.md", "GOALS.md", "ROADMAP.md", "FINDINGS.md")


class KnowledgeSeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = {name: (ROOT / name).read_text(encoding="utf-8") for name in NAMES}

    def test_relative_document_links_exist(self):
        for name, text in self.docs.items():
            for target in re.findall(r"\]\(([^)]+)\)", text):
                if target.startswith(("https://", "#")):
                    continue
                with self.subTest(document=name, target=target):
                    self.assertTrue((ROOT / target.split("#", 1)[0]).is_file())

    def test_unique_goals_milestones_and_findings(self):
        goals = re.findall(r"^## (G-[A-Z]+) ", self.docs["GOALS.md"], re.M)
        milestones = re.findall(r"^\| (M-[A-Z]+) \|", self.docs["ROADMAP.md"], re.M)
        findings = re.findall(r"^## (F-[A-Z]+-\d{3}) ", self.docs["FINDINGS.md"], re.M)
        for ids in (goals, milestones, findings):
            self.assertTrue(ids)
            self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(goals), {"G-ORCHESTRATION", "G-RESEARCH"})
        refs = re.findall(r"Goal/milestone: (G-[A-Z]+) / (M-[A-Z]+)\.", self.docs["FINDINGS.md"])
        self.assertEqual(len(refs), len(findings))
        for goal, milestone in refs:
            self.assertIn(goal, goals)
            self.assertIn(milestone, milestones)

    def test_staged_authority_boundary(self):
        self.assertIn("V2 authoritative until explicit cutover", self.docs["ONBOARDING.md"])
        self.assertIn("staged for operator pinning", self.docs["GOALS.md"])
        self.assertIn("LocalOps is the sole human Work Queue console", self.docs["ONBOARDING.md"])
        self.assertIn("Fenced curation is not yet activated", self.docs["FINDINGS.md"])
        self.assertIn("merging.md", self.docs["ONBOARDING.md"])


    def test_localops_first_gate_in_all_entrypoints(self):
        for name in ("AGENTS.md", "ONBOARDING.md", "docs/v2-agent-continuity.md",
                     "docs/v2-universal-prompts.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            with self.subTest(document=name):
                self.assertIn("FIRST ACTION", text[:2500])
                self.assertIn("No substantive work without a verified claim", text[:2500])
                self.assertIn("manager recovery", text[:3000].lower())

    def test_manager_recovery_preserves_authority_and_fencing(self):
        onboarding = self.docs["ONBOARDING.md"]
        continuity = (ROOT / "docs/v2-agent-continuity.md").read_text(encoding="utf-8")
        for phrase in ("explicit sole-manager succession", "not a timed lease",
                       "Do not infer V2 expiry", "V2 comments are not atomic locks",
                       "superseded manager must stop", "120 seconds", "stale fence",
                       "No legacy designation"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, continuity)
        self.assertIn("S000-MANAGER is a permanent task, never a permanent chat owner", onboarding)
        self.assertIn("manager-authorized worker", onboarding)
        self.assertIn("do not fall back to V2", onboarding)

    def test_copyable_prompts_require_entry_gate(self):
        prompts = (ROOT / "docs/v2-universal-prompts.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```text\n(.*?)```", prompts, re.S)
        self.assertEqual(len(blocks), 3)
        for block in blocks:
            self.assertIn("FIRST ACTION", block)
            self.assertIn("ONBOARDING.md", block)
            self.assertIn("broker", block)


if __name__ == "__main__":
    unittest.main()
