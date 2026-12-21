import json, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check.py"


class Tests(unittest.TestCase):
    def run_check(self, path, *args):
        p = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(path), *map(str, args)],
            capture_output=True,
            text=True,
        )
        return p.returncode, json.loads(p.stdout)

    def test_design_is_not_result(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.md"
            r = Path(d) / "rules.json"
            r.write_text(
                json.dumps(
                    {
                        "narrative": {
                            "start_sections": ["2.1 "],
                            "validation_sections": ["外部验证"],
                            "early_phrases": ["关键基因"],
                        }
                    }
                )
            )
            p.write_text(
                "# 1.1 目的\n拟寻找关键基因\n# 2.1 分析\n已找到关键基因\n# 2.2 外部验证\n确定关键基因"
            )
            _, out = self.run_check(p, "--rules", r)
            self.assertEqual(
                [x["location"] for x in out["findings"] if x["type"] == "early_naming"],
                ["段落 4"],
            )

    def test_markdown(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.md"
            r = Path(d) / "rules.json"
            r.write_text(
                json.dumps(
                    {
                        "narrative": {
                            "validation_sections": ["验证"],
                            "early_phrases": ["确定核心基因"],
                        }
                    }
                )
            )
            p.write_text(
                "# 方法\n确定核心基因的方法\n# 验证\n已完成\n# 结果\n确定核心基因\n图1 结果 [1-2]\n# 参考文献\n[1] A\n[2] B\n"
            )
            code, out = self.run_check(p, "--rules", r)
            self.assertEqual(code, 0)
            self.assertEqual(out["findings"], [])
            p.write_text(
                "# 结果\n确定核心基因\n图1\n图3\n图3\n待补充 [1-2]\n# 参考文献\n[1] A\n"
            )
            _, out = self.run_check(p, "--rules", r)
            self.assertTrue(
                {
                    "early_naming",
                    "figure_missing",
                    "figure_duplicate",
                    "placeholder",
                    "reference_missing",
                }
                <= {x["type"] for x in out["findings"]}
            )
            self.assertNotIn("确定核心基因", json.dumps(out, ensure_ascii=False))

    def test_realistic_structure(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.docx"
            r = Path(d) / "rules.json"
            r.write_text(
                json.dumps(
                    {
                        "narrative": {
                            "validation_sections": ["表达验证"],
                            "early_phrases": ["确定核心基因"],
                        }
                    }
                )
            )
            ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            body = "<w:p><w:r><w:t>参考文献</w:t><w:tab/><w:t>12</w:t></w:r></w:p>"
            for text in [
                "2.5 双队列全候选表达验证与年龄组区分效能评估",
                "AutoDock 方法（图 1）[1–3]",
                "图 0.1 流程图",
                "图 1 标题",
                "确定核心基因",
                "参考文献",
                "说明",
                "参考文献",
                "[1] A",
                "[2] B",
                "[3] C",
            ]:
                body += "<w:p><w:r><w:t>" + text + "</w:t></w:r></w:p>"
            body += "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>图 9 确定核心基因 [8]</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr(
                    "word/document.xml",
                    '<w:document xmlns:w="'
                    + ns
                    + '"><w:body>'
                    + body
                    + "</w:body></w:document>",
                )
            _, out = self.run_check(p, "--rules", r)
            self.assertEqual(out["findings"], [])
            self.assertEqual(out["coverage"]["figure_caption_count"], 1)
            self.assertEqual(out["coverage"]["citation_count"], 1)
            self.assertEqual(out["coverage"]["reference_entry_count"], 3)
            self.assertTrue(out["coverage"]["validation_section_recognized"])
            r.write_text(
                json.dumps(
                    {
                        "narrative": {
                            "validation_sections": ["未出现"],
                            "early_phrases": ["短语"],
                        }
                    }
                )
            )
            _, out = self.run_check(p, "--rules", r)
            self.assertEqual(out["coverage"]["narrative"], "unknown")

    def test_docx_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.docx"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr(
                    "word/document.xml",
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:ins><w:r><w:t>文字</w:t></w:r></w:ins></w:p></w:body></w:document>',
                )
                z.writestr(
                    "word/comments.xml",
                    '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:comment w:id="0"/></w:comments>',
                )
            _, out = self.run_check(p)
            self.assertEqual(
                {x["type"] for x in out["findings"]}, {"comments", "revisions"}
            )
            self.assertEqual(out["coverage"]["references"], "unknown")
            self.assertEqual(self.run_check(Path(d) / "missing.docx")[0], 1)


if __name__ == "__main__":
    unittest.main()
