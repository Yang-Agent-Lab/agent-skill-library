import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/run.py"


class Cases(unittest.TestCase):
    def test_cases(self):
        header = "cell,donor,group,cell_type\n"
        cases = [
            ("c1,d1,A,T\n", True),
            ("c1,d1,A,T\nc2,d2,B,B\n", True),
            ("c1,d1,A,T\nc2,d1,A,B\n", True),
            ("c1,d1,A,T\nc1,d2,B,T\n", False),
            ("c1,d1,A,T\nc2,d1,B,T\n", False),
            ("c1,d1,,T\n", False),
        ]
        cases.extend(
            [
                ("c1,d1,NA,T\n", False),
                (" c1,d1,A,T\n", False),
                ("c1,NULL,A,T\n", False),
                ("c1,d1,A,NaN\n", False),
            ]
        )
        for body, expected in cases:
            with self.subTest(body=body), tempfile.TemporaryDirectory() as d:
                p = Path(d)
                (p / "input").write_text(header + body)
                result = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(SCRIPT),
                        str(p / "input"),
                        str(p / "out"),
                    ],
                    capture_output=True,
                )
                self.assertEqual(result.returncode == 0, expected)
