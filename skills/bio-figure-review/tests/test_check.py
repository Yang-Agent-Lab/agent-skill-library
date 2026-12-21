import json, pathlib, subprocess, tempfile, unittest, struct, zlib, zipfile

S = pathlib.Path(__file__).parents[1] / "scripts/check.py"


def chunk(t, d):
    return (
        struct.pack(">I", len(d))
        + t
        + d
        + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    )


def png(dpi=23622, pixel=b"\x00\x00\x00"):
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"pHYs", struct.pack(">IIB", dpi, dpi, 1))
        + chunk(b"IDAT", zlib.compress(b"\x00" + pixel))
        + chunk(b"IEND", b"")
    )


class Check(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.r = pathlib.Path(self.t.name)

    def tearDown(self):
        self.t.cleanup()

    def runcheck(self, *args):
        return json.loads(
            subprocess.check_output(
                ["python3", "-B", str(S), str(self.r), *map(str, args)]
            )
        )

    def pair(self, path="a", data=None):
        f = self.r / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.with_suffix(".png").write_bytes(data or png())
        f.with_suffix(".pdf").write_bytes(b"%PDF-1.4\n%%EOF")

    def report(self, data, other=None):
        f = self.r / "r.docx"
        extra = f'<x r:embed="{other}"/>' if other else ""
        with zipfile.ZipFile(f, "w") as z:
            z.writestr(
                "word/document.xml",
                f'<d xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><x r:embed="r1"/>{extra}</d>',
            )
            z.writestr(
                "word/_rels/document.xml.rels",
                '<Relationships><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/x.png"/><Relationship Id="r2" Type="rel/image" Target="media/y.png"/></Relationships>',
            )
            z.writestr("word/media/x.png", data)
            z.writestr("word/media/y.png", png(12000))
        return f

    def test_extra_and_reused_images(self):
        self.pair()
        for key, code in [("r1", "duplicate_mapping"), ("r2", "report_extra")]:
            with self.subTest(key=key):
                obj = self.runcheck("--report", self.report(png(), key))
                self.assertEqual(obj["status"], "review")
                self.assertEqual(obj["coverage"]["report_references"], 2)
                self.assertEqual(obj["findings"][0]["code"], code)
                self.assertEqual(obj["findings"][0]["location"], "报告图片 #2")

    def test_unreadable_report_does_not_hide_missing_pair(self):
        (self.r / "a.png").write_bytes(png())
        self.assertEqual(
            self.runcheck("--report", self.r / "bad.docx")["status"], "block"
        )

    def test_empty(self):
        self.assertEqual(self.runcheck()["status"], "unknown")

    def test_missing(self):
        (self.r / "a.png").write_bytes(png())
        self.assertEqual(self.runcheck()["status"], "block")

    def test_corrupt(self):
        self.pair()
        (self.r / "a.pdf").write_bytes(b"bad")
        self.assertEqual(self.runcheck()["status"], "block")

    def test_low_dpi(self):
        self.pair(data=png(1000))
        self.assertEqual(self.runcheck("--min-dpi", 600)["status"], "block")

    def test_duplicate_names(self):
        self.pair("x/a")
        self.pair("y/a")
        self.assertEqual(self.runcheck()["coverage"]["pairs"], 2)

    def test_reference(self):
        self.pair()
        self.assertEqual(
            self.runcheck("--report", self.report(png()))["status"], "clear"
        )

    def test_changed_image(self):
        self.pair()
        self.assertEqual(
            self.runcheck("--report", self.report(png(pixel=b"\xff\x00\x00")))[
                "status"
            ],
            "review",
        )

    def test_default_no_dpi_threshold(self):
        self.pair(data=png(1000))
        self.assertEqual(self.runcheck()["status"], "clear")

    def test_root_link(self):
        link = self.r / "link"
        link.symlink_to(self.r, target_is_directory=True)
        result = json.loads(
            subprocess.check_output(["python3", "-B", str(S), str(link)])
        )
        self.assertEqual(result["status"], "unknown")

    def test_broken_report(self):
        self.pair()
        f = self.report(png())
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("word/document.xml", "bad")
        self.assertEqual(self.runcheck("--report", f)["status"], "unknown")

    def test_symlink(self):
        (self.r / "a.png").symlink_to("/etc/passwd")
        self.assertEqual(self.runcheck()["status"], "block")


if __name__ == "__main__":
    unittest.main()
