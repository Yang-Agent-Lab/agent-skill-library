import csv
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/run.R"


class CoxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("Rscript"):
            raise unittest.SkipTest("Rscript unavailable")
        result = subprocess.run(
            [
                "Rscript",
                "--vanilla",
                "-e",
                "quit(status=ifelse(requireNamespace('survival', quietly=TRUE),0,1))",
            ],
            capture_output=True,
        )
        if result.returncode:
            raise unittest.SkipTest("survival unavailable")

    def test_model_and_invalid_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            source = path / "data.csv"
            with source.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["id", "time", "event", "age"])
                for i in range(1, 41):
                    writer.writerow(
                        [f"{i:03}", i + (i % 3), int(i % 3 != 0), (i * 7) % 23]
                    )
            command = [
                "Rscript",
                "--vanilla",
                str(SCRIPT),
                str(source),
                str(path / "result"),
                "age",
            ]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((path / "result/ph_test.csv").exists())
            with (path / "result/summary.csv").open() as stream:
                summary = next(csv.DictReader(stream))
            self.assertEqual(int(summary["n"]), 40)
            self.assertEqual(int(summary["events"]), 27)
            with (path / "result/coefficients.csv").open() as stream:
                hr = float(next(csv.DictReader(stream))["HR"])
            self.assertTrue(math.isfinite(hr) and hr > 0)
            source.write_text("id,time,event,age\n001,1,1,3\n001,2,0,4\n")
            duplicate = command.copy()
            duplicate[-2] = str(path / "duplicate")
            self.assertNotEqual(
                subprocess.run(duplicate, capture_output=True).returncode, 0
            )
            self.assertNotEqual(
                subprocess.run(command, capture_output=True).returncode, 0
            )
            command[-1] = "event"
            command[-2] = str(path / "bad")
            self.assertNotEqual(
                subprocess.run(command, capture_output=True).returncode, 0
            )
            source.write_text("id,time,event,age\na,0,1,3\na,2,0,4\n")
            command[-1] = "age"
            self.assertNotEqual(
                subprocess.run(command, capture_output=True).returncode, 0
            )


if __name__ == "__main__":
    unittest.main()
