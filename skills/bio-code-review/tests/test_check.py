import json
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check.py"


class CheckTest(unittest.TestCase):
    def test_findings_and_symlink(self):
        with (
            tempfile.TemporaryDirectory() as d,
            tempfile.TemporaryDirectory() as outside,
        ):
            root = Path(d)
            (root / "scripts" / "nested").mkdir(parents=True)
            (root / "a.R").write_text('write.csv(x, file.path("out", "result.csv"))\n')
            (root / "scripts" / "nested" / "b.R").write_text(
                'f <- function(x) x; source("x.R")\nwrite.csv(x, "result.csv")\n'
            )
            (Path(outside) / "secret.R").write_text('source("secret")')
            (root / "scripts" / "link").symlink_to(outside)
            out = subprocess.check_output(
                ["python3", "-B", str(SCRIPT), str(root)], text=True
            )
            data = json.loads(out)
            kinds = {x["kind"] for x in data["findings"]}
            self.assertTrue(
                {
                    "nested_script",
                    "function_or_anonymous",
                    "dynamic_execution",
                    "multiple_statements",
                    "duplicate_output_basename",
                }
                <= kinds
            )
            self.assertEqual(data["coverage"]["scripts"], 2)
            self.assertNotIn(outside, out)
            self.assertNotIn("secret", out)

    def test_false_positives_and_empty(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            data = json.loads(
                subprocess.check_output(["python3", "-B", str(SCRIPT), d], text=True)
            )
            self.assertEqual(data["status"], "unknown")
            (root / "a.R").write_text(
                'x <- cv$lambda.1se # ; lambda\ny <- "lambda; value"\nannotate("text", x=1.2, size=2.3)\nwrite.csv(x, "one/out.csv")\n'
            )
            (root / "b.R").write_text(
                'out <- "two"\nwrite.csv(x, file.path(out, "out.csv"))\n'
            )
            data = json.loads(
                subprocess.check_output(["python3", "-B", str(SCRIPT), d], text=True)
            )
            self.assertEqual(data["findings"], [])
            (root / "a.R").write_text('annotate("text", label="P = 0.03")\n')
            data = json.loads(
                subprocess.check_output(["python3", "-B", str(SCRIPT), d], text=True)
            )
            self.assertIn(
                "hardcoded_plot_statistic", {x["kind"] for x in data["findings"]}
            )

    def test_invalid_root(self):
        result = subprocess.run(
            ["python3", "-B", str(SCRIPT), "/not/a/real/root"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "error")


if __name__ == "__main__":
    unittest.main()
