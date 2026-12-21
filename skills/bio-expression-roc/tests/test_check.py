import csv, os, pathlib, random, shutil, subprocess, tempfile, unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "run.R"
R = shutil.which("Rscript")


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        csv.writer(f).writerows(rows)


def available(packages):
    if not R:
        return False
    code = (
        "quit(status=ifelse(all(sapply(c("
        + ",".join(repr(x) for x in packages)
        + "), requireNamespace, quietly=TRUE)),0,1))"
    )
    return (
        subprocess.run([R, "--vanilla", "-e", code], capture_output=True).returncode
        == 0
    )


class TestROC(unittest.TestCase):
    def test_fixed_direction(self):
        if not available(["pROC"]):
            self.skipTest("pROC unavailable")
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            samples = [f"{i:03d}" for i in range(8)]
            validation_samples = [f"v{i:03d}" for i in range(8)]
            write_csv(
                p / "train.csv", [["gene"] + samples, ["g1", 1, 2, 3, 4, 8, 9, 10, 11]]
            )
            write_csv(
                p / "validation.csv",
                [["gene"] + validation_samples, ["g1", 8, 9, 10, 11, 1, 2, 3, 4]],
            )
            write_csv(
                p / "groups.csv",
                [["sample", "group"]]
                + [
                    [s, "C" if i < 4 else "T"]
                    for i, s in reversed(list(enumerate(samples)))
                ],
            )
            write_csv(
                p / "validation_groups.csv",
                [["sample", "group"]]
                + [
                    [s, "C" if i < 4 else "T"]
                    for i, s in reversed(list(enumerate(validation_samples)))
                ],
            )
            (p / "genes.txt").write_text("g1\n")
            cmd = [
                R,
                "--vanilla",
                str(SCRIPT),
                "train.csv",
                "groups.csv",
                "validation.csv",
                "validation_groups.csv",
                "genes.txt",
                "C",
                "T",
            ]
            overlap = cmd.copy()
            overlap[5] = "train.csv"
            overlap[6] = "groups.csv"
            self.assertNotEqual(
                subprocess.run(overlap, cwd=p, capture_output=True).returncode, 0
            )
            self.assertFalse((p / "results").exists())
            original_groups = (p / "validation_groups.csv").read_text()
            (p / "validation_groups.csv").write_text(
                original_groups.replace("v000,C", " v000,C")
            )
            self.assertNotEqual(
                subprocess.run(cmd, cwd=p, capture_output=True).returncode, 0
            )
            self.assertFalse((p / "results").exists())
            (p / "validation_groups.csv").write_text(original_groups)
            subprocess.run(cmd, cwd=p, check=True, capture_output=True)
            with open(p / "results/expression_roc.csv") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["locked_direction"] for r in rows], ["<", "<"])
            self.assertEqual(float(rows[0]["auc"]), 1)
            self.assertEqual(float(rows[1]["auc"]), 0)
            self.assertLess(float(rows[1]["case_minus_control"]), 0)
            self.assertNotEqual(
                subprocess.run(cmd, cwd=p, capture_output=True).returncode, 0
            )


if __name__ == "__main__":
    unittest.main()
