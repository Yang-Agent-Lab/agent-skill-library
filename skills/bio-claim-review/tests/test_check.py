import csv, json, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check.py"


class Claims(unittest.TestCase):
    def check(self, text, sheet="test,0.1235", as_word=False, **options):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "table.csv").write_text("cohort,metric\n" + sheet, encoding="utf-8")
            report = root / ("report.docx" if as_word else "report.md")
            if as_word:
                with zipfile.ZipFile(report, "w") as z:
                    z.writestr(
                        "word/document.xml",
                        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Metric</w:t></w:r><w:r><w:t>'
                        + text
                        + "</w:t></w:r></w:p></w:body></w:document>",
                    )
            else:
                report.write_text(text)
            rule = {
                "anchor": "Metric",
                "table": "table.csv",
                "column": "metric",
                "where": {"cohort": "test"},
            }
            rule.update(options)
            config = root / "claims.json"
            config.write_text(json.dumps([rule]))
            out = subprocess.check_output(
                [sys.executable, "-B", SCRIPT, report, config], text=True
            )
            self.assertNotIn(tmp, out)
            return json.loads(out)["status"]

    def test_round(self):
        self.assertEqual(self.check("Metric 0.124", digits=3), "clear")
        self.assertEqual(self.check("Metric 0.123", digits=3), "block")

    def test_word_percent(self):
        self.assertEqual(self.check(" 12.35%", as_word=True, percent=True), "clear")

    def test_sign(self):
        self.assertEqual(self.check("Metric −0.1235"), "block")

    def test_pvalue(self):
        self.assertEqual(
            self.check("Metric < 0.05", "test,0.05", operator="<"), "block"
        )
        self.assertEqual(
            self.check("Metric < 0.05", "test,1e-5", operator="<"), "clear"
        )

    def test_ambiguity(self):
        self.assertEqual(self.check("Metric 1\nMetric 1"), "review")
        self.assertEqual(self.check("Metric 1", "test,1\ntest,2"), "review")

    def test_incomplete(self):
        self.assertEqual(self.check("no anchor"), "unknown")
        self.assertEqual(self.check("Metric 1", "test,NaN"), "unknown")
        self.assertEqual(self.check("Metric 1", table="../x.csv"), "unknown")

    def test_complex_values(self):
        self.assertEqual(self.check("Metric 1,251"), "review")
        self.assertEqual(self.check("Metric 1.3 × 10⁻³"), "review")

    def test_missing_key(self):
        self.assertEqual(self.check("Metric 0.15", where={}), "unknown")
