import json, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check.py"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
W15 = "http://schemas.microsoft.com/office/word/2012/wordml"


class Check(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def doc(self, name, comments=None, ext=None, revision=False):
        p = self.path / name
        with zipfile.ZipFile(p, "w") as z:
            z.writestr(
                "word/document.xml",
                f'<w:document xmlns:w="{W}"><w:body>'
                + ("<w:ins/>" if revision else "")
                + "</w:body></w:document>",
            )
            if comments is not None:
                z.writestr(
                    "word/comments.xml",
                    f'<w:comments xmlns:w="{W}" xmlns:w14="{W14}">{comments}</w:comments>',
                )
            if ext is not None:
                z.writestr(
                    "word/commentsExtended.xml",
                    f'<w15:commentsEx xmlns:w15="{W15}">{ext}</w15:commentsEx>',
                )
        return p

    def runcheck(self, p, stage="final", original=None):
        args = [sys.executable, "-B", str(SCRIPT), str(p), "--stage", stage]
        if original:
            args += ["--original", str(original)]
        return json.loads(subprocess.check_output(args))["status"]

    def test_clean(self):
        self.assertEqual(self.runcheck(self.doc("a")), "clear")

    def test_empty(self):
        self.assertEqual(self.runcheck(self.doc("a", "")), "clear")

    def test_comment(self):
        self.assertEqual(self.runcheck(self.doc("a", "<w:comment/>")), "block")

    def test_revision(self):
        self.assertEqual(self.runcheck(self.doc("a", revision=True)), "block")

    def test_missing_original(self):
        old = self.doc("o", "<w:comment><w:p><w:r><w:t>x</w:t></w:r></w:p></w:comment>")
        self.assertEqual(self.runcheck(self.doc("a"), "revision", old), "block")

    def test_no_reply(self):
        c = '<w:comment><w:p w14:paraId="A"><w:r><w:t>x</w:t></w:r></w:p></w:comment>'
        e = '<w15:commentEx w15:paraId="A"/>'
        old = self.doc("o", c, e)
        self.assertEqual(
            self.runcheck(self.doc("a", c, e, True), "revision", old), "block"
        )

    def test_reply(self):
        c = '<w:comment><w:p w14:paraId="A"><w:r><w:t>x</w:t></w:r></w:p></w:comment>'
        reply = (
            '<w:comment><w:p w14:paraId="B"><w:r><w:t>y</w:t></w:r></w:p></w:comment>'
        )
        e = '<w15:commentEx w15:paraId="A"/><w15:commentEx w15:paraId="B" w15:paraIdParent="A"/>'
        old = self.doc("o", c)
        self.assertEqual(
            self.runcheck(self.doc("a", c + reply, e, True), "revision", old), "clear"
        )

    def test_invalid(self):
        self.assertEqual(self.runcheck(self.path / "absent"), "unknown")

    def test_empty_reply(self):
        c = '<w:comment><w:p w14:paraId="A"><w:r><w:t>x</w:t></w:r></w:p></w:comment>'
        e = '<w15:commentEx w15:paraId="A"/><w15:commentEx w15:paraId="B" w15:paraIdParent="A"/>'
        self.assertEqual(
            self.runcheck(
                self.doc(
                    "a", c + '<w:comment><w:p w14:paraId="B"/></w:comment>', e, True
                ),
                "revision",
                self.doc("o", c),
            ),
            "block",
        )

    def test_reply_cannot_replace_original(self):
        c = '<w:comment><w:p w14:paraId="A"><w:r><w:t>x</w:t></w:r></w:p></w:comment>'
        d = c.replace('A"', 'B"').replace(">x<", ">y<")
        e = '<w15:commentEx w15:paraId="B"/><w15:commentEx w15:paraId="A" w15:paraIdParent="B"/>'
        self.assertEqual(
            self.runcheck(self.doc("a", d + c, e, True), "revision", self.doc("o", c)),
            "block",
        )

    def test_missing_threads(self):
        c = "<w:comment><w:p><w:r><w:t>x</w:t></w:r></w:p></w:comment>"
        self.assertEqual(
            self.runcheck(
                self.doc("a", c, revision=True), "revision", self.doc("o", c)
            ),
            "review",
        )


if __name__ == "__main__":
    unittest.main()
