import hashlib, json, struct, subprocess, sys, tempfile, unittest, zipfile, zlib
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check.py"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def image():
    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"pHYs", struct.pack(">IIB", 23622, 23622, 1))
        + chunk(b"IDAT", zlib.compress(b"\0\0\0\0"))
        + chunk(b"IEND", b"")
    )


class Preflight(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.doc = self.root / "final.docx"
        self.cfg = {}

    def save(self, name, data):
        (self.root / name).write_text(json.dumps(data, ensure_ascii=False))

    def document(self, comments=False):
        lines = [
            "2.1 Analysis",
            "Test AUC = 0.84 [1]",
            "2.2 Validation",
            "图 1 Example",
            "参考文献",
            "[1] Example",
        ]
        ps = "".join(f"<w:p><w:r><w:t>{v}</w:t></w:r></w:p>" for v in lines)
        with zipfile.ZipFile(self.doc, "w") as z:
            z.writestr(
                "word/document.xml",
                f'<w:document xmlns:w="{W}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:body>{ps}<w:p><w:r><w:drawing r:embed="img"/></w:r></w:p></w:body></w:document>',
            )
            z.writestr("word/media/a.png", image())
            z.writestr(
                "word/_rels/document.xml.rels",
                '<Relationships><Relationship Id="img" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/a.png"/></Relationships>',
            )
            if comments:
                z.writestr(
                    "word/comments.xml",
                    f'<w:comments xmlns:w="{W}"><w:comment w:id="3"><w:p><w:r><w:t>internal note</w:t></w:r></w:p></w:comment></w:comments>',
                )

    def run_check(self, stage="final", markdown=False):
        self.save("review.json", self.cfg)
        args = [
            sys.executable,
            "-B",
            SCRIPT,
            self.root,
            "--stage",
            stage,
            "--config",
            "review.json",
        ]
        if markdown:
            args += ["--format", "markdown"]
        p = subprocess.run(args, text=True, capture_output=True)
        self.assertNotIn("internal note", p.stdout)
        self.assertNotIn(str(self.root), p.stdout)
        if markdown:
            return p.stdout
        data = json.loads(p.stdout)
        self.assertFalse(data["auto_approval"])
        self.assertEqual(
            p.returncode,
            {"block": 2, "review": 1, "unknown": 3, "clear": 0}[data["status"]],
        )
        self.checks = {x.get("check"): x for x in data["checks"]}
        return data

    def full(self):
        self.document()
        (self.root / "figures").mkdir()
        (self.root / "figures/a.png").write_bytes(image())
        (self.root / "figures/a.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
        (self.root / "scripts").mkdir()
        (self.root / "scripts/a.R").write_text("x <- 2\n")
        (self.root / "samples.csv").write_text(
            "sample,unit,group,cohort\ns1,u1,C,A\ns2,u2,T,B\n"
        )
        (self.root / "table.csv").write_text("split,auc\ntest,0.844\n")
        self.save(
            "claims.json",
            [
                dict(
                    table="table.csv",
                    where=dict(split="test"),
                    column="auc",
                    anchor="Test AUC",
                    digits=2,
                )
            ],
        )
        self.save(
            "rules.json",
            dict(
                narrative=dict(
                    validation_sections=["Validation"], early_phrases=["selected"]
                )
            ),
        )
        self.save(
            "methods.json",
            dict(report=dict(method="top-k", k=2), executed=dict(method="top-k", k=2)),
        )
        self.save("writes.json", dict(writes=[dict(writer="first", path="out.csv")]))
        self.cfg = dict(
            plan=[
                dict(
                    file="final.docx",
                    sha256=hashlib.sha256(self.doc.read_bytes()).hexdigest(),
                )
            ],
            rules="rules.json",
            min_dpi=600,
            design="samples.csv",
            design_type="independent",
            require_cohort=True,
            methods="methods.json",
            claims="claims.json",
            writes="writes.json",
            counts=[dict(file="table.csv", key=["split"], expect_unique=1)],
        )

    def test_all_declared(self):
        self.full()
        result = self.run_check()
        self.assertEqual(result["summary"], {"clear": 10}, result)

    def test_unrecognized_manifest_field(self):
        self.full()
        self.cfg["require_folds"] = True
        self.assertEqual(self.run_check()["status"], "unknown")
        self.assertEqual(self.checks["plan"]["findings"][0]["code"], "unknown_field")

    def test_missing_material(self):
        self.assertEqual(self.run_check()["summary"], {"unknown": 10})

    def test_changed_file(self):
        self.full()
        self.cfg["plan"][0]["sha256"] = "0" * 64
        self.assertEqual(self.run_check()["status"], "block")
        self.assertEqual(self.checks["plan"]["findings"][0]["code"], "version")

    def test_revision_distinct(self):
        self.document(True)
        self.assertEqual(self.run_check()["status"], "block")
        self.run_check("revision")
        self.assertEqual(self.checks["revision"]["status"], "review")
        self.assertFalse(
            any(f.get("type") == "comments" for f in self.checks["report"]["findings"])
        )

    def test_method_and_claim_and_count(self):
        self.full()
        (self.root / "table.csv").write_text("split,auc\ntest,0.72\n")
        self.cfg["counts"][0]["expect_unique"] = 2
        self.save(
            "methods.json",
            dict(
                report=dict(method="top-k", k=2),
                executed=dict(method="relative-max", threshold=0.25),
            ),
        )
        self.run_check()
        for k in ["methods", "claims", "counts"]:
            self.assertEqual(self.checks[k]["status"], "block")
        self.assertIn("需人工核对", self.run_check(markdown=True))

    def test_path_escape(self):
        self.full()
        self.cfg.update(report="../outside.docx", methods="/etc/hosts")
        self.run_check()
        self.assertEqual(self.checks["revision"]["status"], "unknown")
        self.assertEqual(self.checks["methods"]["status"], "unknown")
        self.assertEqual(self.checks["counts"]["status"], "clear")

    def test_unknown_does_not_hide_blocking(self):
        self.cfg["plan"] = [{"file": "absent.txt"}]
        self.document(True)
        self.assertEqual(self.run_check()["status"], "block")

    def test_writes(self):
        self.full()
        self.save(
            "writes.json",
            dict(
                writes=[
                    dict(writer="a", path="a.csv"),
                    dict(writer="b", path="./a.csv"),
                ]
            ),
        )
        self.assertEqual(self.run_check()["status"], "review")
        self.assertEqual(self.checks["writes"]["coverage"]["conflicts"], 1)
