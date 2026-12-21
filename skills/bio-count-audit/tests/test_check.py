import json
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check.py"


class TestCounts(unittest.TestCase):
    def run_case(self, content, *args, suffix=".csv"):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ("input" + suffix)
            p.write_text(content, encoding="utf-8")
            result = subprocess.run(
                ["python3", "-B", str(SCRIPT), str(p), *args],
                capture_output=True,
                text=True,
            )
            self.assertNotIn(d, result.stdout)
            return result.returncode, json.loads(result.stdout)

    def test_clean_tsv_and_off_by_one(self):
        text = "\ufeffa\tb\tunit\nx\ty\tu1\nx\tz\tu2\n"
        code, data = self.run_case(
            text,
            "--key",
            "a",
            "--key",
            "b",
            "--unit",
            "unit",
            "--expect-rows",
            "2",
            "--expect-unique",
            "2",
            "--expect-units",
            "2",
            suffix=".tsv",
        )
        self.assertEqual((code, data["status"]), (0, "ok"))
        code, data = self.run_case(
            text, "--key", "a", "--key", "b", "--expect-unique", "3", suffix=".tsv"
        )
        self.assertEqual(code, 2)
        self.assertEqual(data["findings"][0]["code"], "expected_unique_mismatch")
        self.assertIsNone(data["coverage"]["independent_units"])

    def test_duplicates_missing_and_bad_row(self):
        code, data = self.run_case(
            "a,b,u\nx,y,one\nx,y,two\n,z,\nshort\n",
            "--key",
            "a",
            "--key",
            "b",
            "--unit",
            "u",
        )
        self.assertEqual(code, 0)
        self.assertEqual(data["status"], "warning")
        self.assertEqual(
            [
                data["coverage"][k]
                for k in (
                    "raw_rows",
                    "unique_keys",
                    "independent_units",
                    "duplicate_key_rows",
                    "missing_key_rows",
                    "bad_rows",
                )
            ],
            [4, 1, 2, 1, 1, 1],
        )

    def test_duplicate_header(self):
        code, data = self.run_case("a,a\nx,y\n", "--key", "a")
        self.assertEqual(code, 2)
        self.assertEqual(data["findings"][0]["code"], "duplicate_header")
        self.assertIsNone(data["coverage"]["raw_rows"])

    def test_missing_unit_argument(self):
        code, data = self.run_case("a\nx\n", "--key", "a", "--expect-units", "1")
        self.assertEqual(code, 2)
        self.assertEqual(data["findings"][0]["code"], "unit_column_required")


if __name__ == "__main__":
    unittest.main()
