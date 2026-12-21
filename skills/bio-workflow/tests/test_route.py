from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from route import ENTRY, parse, route


class RoutingTest(unittest.TestCase):
    def setUp(self):
        self.text = ENTRY.read_text(encoding="utf-8")
        self.rules = parse(self.text)

    def test_combined(self):
        self.assertEqual(
            route("请核对图注、分组和去重记录", self.rules),
            ["count", "report", "sample"],
        )

    def test_outside(self):
        self.assertEqual(route("帮忙整理出差发票", self.rules), [])

    def test_repeated(self):
        self.assertEqual(route("方案的任务依赖", self.rules), ["plan"])

    def test_unsafe(self):
        with self.assertRaises(ValueError):
            parse(self.text.replace('"分组"', '"../../x"'))

    def test_single_marker(self):
        with self.assertRaises(ValueError):
            parse(self.text + "\n" + self.text)
