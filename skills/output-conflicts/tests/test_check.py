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
    def test_conflict(self):
        code, result = run_check(
            {
                "writes": [
                    {"writer": "a", "cwd": "x", "path": "../out/a"},
                    {"writer": "b", "path": "out/./a"},
                ]
            }
        )
        self.assertEqual(code, 0)
        self.assertEqual(result["conflicts"][0]["path"], "out/a")

    def test_invalid(self):
        for item in (
            {"writer": "a", "path": "../x"},
            {"writer": "a", "path": ""},
            {"path": "x"},
            3,
        ):
            with self.subTest(item=item):
                code, result = run_check({"writes": [item]})
                self.assertEqual(code, 1)
                self.assertTrue(result["errors"])

    def test_same_writer(self):
        _, result = run_check(
            {"writes": [{"writer": "a", "path": "x"}, {"writer": "a", "path": "./x"}]}
        )
        self.assertFalse(result["conflicts"])

    def test_invalid_root(self):
        code, result = run_check({"writes": "bad"})
        self.assertEqual(code, 1)
        self.assertTrue(result["errors"])
