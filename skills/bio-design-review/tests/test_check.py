import unittest, json, subprocess, tempfile, sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check.py"


class DesignTest(unittest.TestCase):
    def run_case(self, rows, mode="independent", *args):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "table.csv"
            p.write_text("sample,unit,group,cohort,fold\n" + rows)
            raw = subprocess.check_output(
                [sys.executable, "-B", SCRIPT, p, "--design", mode, *args], text=True
            )
            self.assertNotIn("secret-id", raw)
            return json.loads(raw)

    def test_clean(self):
        r = self.run_case("a,secret-id,x,A,1\nb,u2,x,B,2\n")
        self.assertEqual(r["status"], "clear")
        self.assertEqual(r["coverage"]["units"], 2)

    def test_independent(self):
        self.assertEqual(self.run_case("a,u,x,A,1\nb,u,x,A,1")["status"], "block")

    def test_pair(self):
        self.assertEqual(
            self.run_case("a,u,x,A,1\nb,u,y,A,1", "repeated")["status"], "review"
        )

    def test_fold(self):
        self.assertIn(
            "overlap_fold",
            [
                x["code"]
                for x in self.run_case("a,u,x,A,1\nb,u,y,A,2", "repeated")["findings"]
            ],
        )

    def test_cohort(self):
        self.assertIn(
            "overlap_cohort",
            [x["code"] for x in self.run_case("a,u,x,A,1\nb,u,x,B,1")["findings"]],
        )

    def test_missing(self):
        self.assertEqual(self.run_case("a,NA,x,A,1")["status"], "unknown")
        self.assertEqual(
            self.run_case("a,u,x,A,1", "independent", "--require-cohort")["status"],
            "unknown",
        )
