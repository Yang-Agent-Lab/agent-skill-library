import json
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check.py"


def run_check(data):
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json") as file:
        json.dump(data, file)
        file.flush()
        process = subprocess.run(
            ["python3", str(SCRIPT), file.name], capture_output=True, text=True
        )
    return process.returncode, json.loads(process.stdout)


class TestCheck(unittest.TestCase):
    def test_different_same_results(self):
        _, result = run_check(
            {
                "report": {"method": "top-k", "k": 1, "results": ["a"]},
                "executed": {
                    "method": "relative-max",
                    "threshold": 0.5,
                    "results": ["a"],
                },
            }
        )
        self.assertEqual(result["status"], "different")
        self.assertIn("method", result["differences"])

    def test_missing_or_invalid_parameter(self):
        for side in (
            {"method": "top-k"},
            {"method": "top-k", "k": 0},
            {"method": "top-k", "k": True},
            {"method": "relative-max"},
            {"method": "relative-max", "threshold": 2},
        ):
            with self.subTest(side=side):
                _, result = run_check({"report": side, "executed": side})
                self.assertEqual(result["status"], "unknown")

    def test_same(self):
        _, result = run_check(
            {
                "report": {"method": "top-k", "k": 2},
                "executed": {"method": "top-k", "k": 2},
            }
        )
        self.assertEqual(result["status"], "aligned")

    def test_missing_side(self):
        _, result = run_check({"report": {"method": "top-k"}})
        self.assertEqual(result["status"], "unknown")
