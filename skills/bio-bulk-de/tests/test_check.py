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


class TestBulk(unittest.TestCase):
    def run_mode(self, mode, package):
        if not available([package]):
            self.skipTest(f"{package} unavailable")
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            random.seed(42)
            samples = [f"{i:03d}" for i in range(12)]
            rows = [["gene"] + samples]
            for i in range(200):
                vals = [
                    random.randint(40, 100) + (100 if i == 0 and j >= 6 else 0)
                    for j in range(12)
                ]
                rows.append(
                    ["g" + str(i)]
                    + ([v / 20 for v in vals] if mode == "chip" else vals)
                )
            write_csv(p / "matrix.csv", rows)
            write_csv(
                p / "groups.csv",
                [["sample", "group"]]
                + [
                    [s, "C" if i < 6 else "T"]
                    for i, s in reversed(list(enumerate(samples)))
                ],
            )
            cmd = [
                R,
                "--vanilla",
                str(SCRIPT),
                "matrix.csv",
                "groups.csv",
                "C",
                "T",
                mode,
                "0.05",
                "0.5",
            ]
            original_groups = (p / "groups.csv").read_text()
            (p / "groups.csv").write_text(original_groups.replace("000,C", " 000,C"))
            self.assertNotEqual(
                subprocess.run(cmd, cwd=p, capture_output=True).returncode, 0
            )
            self.assertFalse((p / "results").exists())
            (p / "groups.csv").write_text(original_groups)
            subprocess.run(cmd, cwd=p, check=True, capture_output=True)
            with open(p / "results/all.csv") as f:
                output = list(csv.DictReader(f))
            self.assertEqual(len(output), 200)
            self.assertGreater(
                float(next(r for r in output if r["gene"] == "g0")["log2FC"]), 0
            )
            self.assertTrue((p / "results/significant.csv").exists())
            self.assertNotEqual(
                subprocess.run(cmd, cwd=p, capture_output=True).returncode, 0
            )
            cmd[-2] = "invalid"
            self.assertNotEqual(
                subprocess.run(cmd, cwd=p, capture_output=True).returncode, 0
            )

    def test_chip(self):
        self.run_mode("chip", "limma")

    def test_counts(self):
        self.run_mode("counts", "DESeq2")


if __name__ == "__main__":
    unittest.main()
