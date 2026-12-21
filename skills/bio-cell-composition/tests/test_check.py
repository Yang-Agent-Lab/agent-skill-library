import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/run.py"


class Check(unittest.TestCase):
    def test_zero_and_rejection(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            f = p / "cells.csv"
            f.write_text(
                "cell,donor,group,cell_type\nc1,d1,A,T\nc2,d1,A,T\nc3,d2,B,B\n"
            )
            cmd = [sys.executable, "-B", str(SCRIPT), str(f), str(p / "out")]
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            with (p / "out/donor_proportions.csv").open() as h:
                rows = list(csv.DictReader(h))
            self.assertEqual(len(rows), 4)
            self.assertEqual(float(rows[0]["proportion"]), 0)
            f.write_text("cell,donor,group,cell_type\nc1,d1,A,T\nc1,d2,B,B\n")
            cmd[-1] = str(p / "bad")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            f.write_text("cell,donor,group,cell_type\nc1,d1,A,T\nc2,d1,B,B\n")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
