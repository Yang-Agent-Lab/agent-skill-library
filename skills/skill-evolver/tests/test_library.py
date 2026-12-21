"""All examples and simulated scores are isolated from the installed library."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "scripts/library.py"


class EvolutionTest(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.home = Path(box.name)
        self.script = self.home / "lib/skills/skill-evolver/scripts/library.py"
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(SOURCE, self.script)
        shutil.copyfile(SOURCE.with_name("lab.py"), self.script.with_name("lab.py"))
        self.target = self.home / "lib/skills/example/SKILL.md"
        self.candidate = self.home / "candidate.md"
        self.scores = self.home / "comparison.json"
        self.original = (
            "---\nname: example\ndescription: Sample\n---\nUse the checklist.\n"
        )
        self.target.parent.mkdir()
        self.target.write_text(self.original)
        self.candidate.write_text(self.original + "Check the units.\n")
        self.data = {
            "skill": "example",
            "before": self.cli("digest", self.target),
            "after": self.cli("digest", self.candidate),
            "cases": [
                {
                    "id": "a",
                    "split": "dev",
                    "old": True,
                    "new": True,
                    "evidence": "fixture A",
                },
                {
                    "id": "b",
                    "split": "holdout",
                    "old": False,
                    "new": True,
                    "evidence": "fixture B",
                },
            ],
        }

    def cli(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-B", self.script, *args],
            capture_output=True,
            text=True,
            env=dict(os.environ, SKILL_EVOLVER_STATE=str(self.home / "state")),
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return json.loads(result.stdout) if ok else result.stderr

    def promote(self, ok=True):
        self.scores.write_text(json.dumps(self.data))
        return self.cli("promote", self.candidate, self.scores, ok=ok)

    def test_publish_and_restore(self):
        self.assertEqual(self.promote()["new"], 2)
        self.assertEqual(self.target.read_bytes(), self.candidate.read_bytes())
        self.cli("rollback", "example")
        self.assertEqual(self.target.read_text(), self.original)

    def test_new_and_withdraw(self):
        self.target.parent.rename(self.home / "backup")
        self.data["before"] = "absent"
        installed = self.promote()
        self.assertTrue(installed["lab_registered"])
        index = json.loads((self.home / "state/lab/index.json").read_text())
        self.assertEqual(index["items"]["example"]["state"], "pending")
        self.assertEqual(
            Path(index["items"]["example"]["draft"]).read_bytes(),
            self.candidate.read_bytes(),
        )
        self.cli("rollback", "example")
        self.assertFalse(self.target.exists())

    def test_no_improvement(self):
        self.data["cases"][1]["new"] = False
        self.assertIn("No holdout", self.promote(False))

    def test_no_regression(self):
        self.data["cases"][0]["new"] = False
        self.assertIn("Regression", self.promote(False))

    def test_stale(self):
        self.target.write_text(self.original + "New edit")
        self.assertIn("Stale", self.promote(False))

    def test_protected(self):
        for name in ["skill-evolver", "../another", "/private"]:
            self.data["skill"] = name
            self.assertIn("Protected", self.promote(False))

    def test_duplicate(self):
        self.data["cases"][1]["id"] = "a"
        self.assertIn("repeated", self.promote(False))

    def test_no_evidence(self):
        self.data["cases"][0]["evidence"] = ""
        self.assertIn("evidence", self.promote(False))

    def test_changed_after_publish(self):
        self.promote()
        self.target.write_text(self.original + "Someone edited")
        self.assertIn("Unrecognized", self.cli("rollback", "example", ok=False))
