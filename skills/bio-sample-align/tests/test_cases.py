import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/run.py"


class Cases(unittest.TestCase):
    def test_cases(self):
        cases = [
            ("gene,s1\ng,1\n", "sample,group\ns1,A\n", True),
            ("gene,s1\ng,0\n", "sample,group\ns1,B\n", True),
            ("gene,s1\ng,2\n", "sample,group,donor\ns1,A,d1\n", True),
            ("gene,s1,s1\ng,1,2\n", "sample,group\ns1,A\n", False),
            ("gene,s1\ng,1\n", "sample,group\ns2,A\n", False),
            ("gene,s1\ng,\n", "sample,group\ns1,A\n", False),
        ]
        cases.extend(
            [
                ("gene,s1\ng,1\n", "sample,group,extra\ns1,A,\n", True),
                ("gene,gene\ng,1\n", "sample,group\ngene,A\n", False),
                ("gene,s1\n NA,1\n", "sample,group\ns1,A\n", False),
                ("gene,s1\ng,1\n", "sample,group\ns1,NULL\n", False),
                ("gene,s1\ng,1\n", "sample,group\ns1 ,A\n", False),
            ]
        )
        for matrix, metadata, expected in cases:
            with (
                self.subTest(matrix=matrix, metadata=metadata),
                tempfile.TemporaryDirectory() as d,
            ):
                p = Path(d)
                (p / "m").write_text(matrix)
                (p / "a").write_text(metadata)
                result = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(SCRIPT),
                        str(p / "m"),
                        str(p / "a"),
                        str(p / "out"),
                    ],
                    capture_output=True,
                )
                self.assertEqual(result.returncode == 0, expected)
