import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/run.py"


class Check(unittest.TestCase):
    def test_alignment_and_rejection(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            (p / "m.csv").write_text("gene,s1,s2\ng,1,2\n")
            (p / "a.csv").write_text("sample,group,donor\ns2,B,d2\ns1,A,d1\n")
            cmd = [
                sys.executable,
                "-B",
                str(SCRIPT),
                str(p / "m.csv"),
                str(p / "a.csv"),
                str(p / "out"),
            ]
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            with (p / "out/metadata.csv").open() as f:
                self.assertEqual([r["sample"] for r in csv.DictReader(f)], ["s1", "s2"])
            with (p / "out/groups.csv").open() as f:
                reader = csv.DictReader(f)
                self.assertEqual(reader.fieldnames, ["sample", "group"])
                self.assertEqual(
                    list(reader),
                    [{"sample": "s1", "group": "A"}, {"sample": "s2", "group": "B"}],
                )
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            (p / "a.csv").write_text("sample,group,donor\ns2,B,d1\ns1,A,d1\n")
            cmd[-1] = str(p / "bad")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            (p / "m.csv").write_text("gene,s1,s2\ng,NaN,2\n")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
