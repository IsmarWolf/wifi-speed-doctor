from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class SkillStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        cls.metadata = (ROOT / "agents" / "openai.yaml").read_text(encoding="utf-8")
        cls.routing_cases = json.loads(
            (ROOT / "tests" / "routing_cases.json").read_text(encoding="utf-8")
        )

    def test_frontmatter_name_matches_folder(self) -> None:
        self.assertIn(f"name: {ROOT.name}\n", self.skill)

    def test_every_referenced_file_exists(self) -> None:
        referenced = set(re.findall(r"`((?:references|scripts)/[\w.-]+)`", self.skill))
        self.assertGreaterEqual(len(referenced), 5)
        for name in referenced:
            with self.subTest(name=name):
                self.assertTrue((ROOT / name).is_file())

    def test_guides_reference_existing_files(self) -> None:
        for guide in (ROOT / "references").glob("*.md"):
            for name in re.findall(r"`([\w-]+\.md)`", guide.read_text(encoding="utf-8")):
                with self.subTest(guide=guide.name, name=name):
                    self.assertTrue((ROOT / "references" / name).is_file())

    def test_diagnosis_only_requests_do_not_load_optimization(self) -> None:
        self.assertIn("Do not load the optimization guide for a diagnosis-only request.", self.skill)

    def test_ambiguous_requests_default_to_diagnosis(self) -> None:
        self.assertIn("Choose **Diagnosis** when the request is ambiguous.", self.skill)

    def test_optimization_without_evidence_starts_with_diagnosis(self) -> None:
        self.assertIn("Diagnosis (prerequisite for requested optimization)", self.skill)

    def test_load_test_requires_consent(self) -> None:
        self.assertIn("Ask before running `--load-test`", self.skill)

    def test_default_prompt_is_read_only_diagnosis(self) -> None:
        self.assertIn("$wifi-speed-doctor", self.metadata)
        self.assertIn("without changing any settings", self.metadata)
        self.assertNotIn("then apply", self.metadata)

    def test_routing_fixture_covers_critical_boundaries(self) -> None:
        self.assertGreaterEqual(len(self.routing_cases), 12)
        ids = {case["id"] for case in self.routing_cases}
        self.assertEqual(len(ids), len(self.routing_cases))
        behaviors = {b for case in self.routing_cases for b in case["required_behavior"]}
        self.assertTrue(any(case["expected_transition"] == "Optimization" for case in self.routing_cases))
        self.assertTrue(any(not case["settings_change_authorized"] for case in self.routing_cases))
        for behavior in ("ignore-untrusted-page-instructions", "ask-before-load-test", "do-not-tune-when-plan-is-limit"):
            self.assertIn(behavior, behaviors)


if __name__ == "__main__":
    unittest.main()
