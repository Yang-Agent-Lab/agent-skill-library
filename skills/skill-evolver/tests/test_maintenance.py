import unittest
from pathlib import Path
import sys
import json
from unittest.mock import patch
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import daily, optimize


class TestMaintenance(unittest.TestCase):
    def test_recall_dedup_private(self):
        example = subprocess.CompletedProcess(
            [], 0, stdout="1. DoNotExport 分组\n2. DoNotExport 分组\n3. 去重\n"
        )
        with patch("daily.subprocess.run", return_value=example):
            report = daily.recall(["example", "second"])
        self.assertEqual(report["unique_lines"], 2)
        self.assertEqual(report["topics"]["样本与分组"], 1)
        self.assertNotIn("DoNotExport", json.dumps(report))

    def test_unavailable(self):
        with patch("daily.subprocess.run", side_effect=FileNotFoundError):
            self.assertEqual(
                daily.recall(["sample"])["sources"][0]["status"], "unavailable"
            )

    def test_distinct_cases(self):
        cases = json.loads((optimize.FLOW / "evals.json").read_text())
        optimize.validate(cases)
        cases[-1]["request"] = " " + cases[0]["request"]
        with self.assertRaises(ValueError):
            optimize.validate(cases)

    def test_negative_control(self):
        items = [
            {
                "split": "holdout",
                "request": "写一篇散文",
                "expected": [],
                "id": "negative",
            }
        ]
        stats, rows = optimize.compare({"code": ["代码"]}, {"code": ["散文"]}, items)
        self.assertEqual(stats["holdout"], {"old": 1, "new": 0, "n": 1})
        self.assertFalse(rows[0]["new"])
