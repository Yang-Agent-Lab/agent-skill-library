from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from route import ENTRY, parse, route, execution_tools


class RoutingTest(unittest.TestCase):
    def setUp(self):
        self.text = ENTRY.read_text(encoding="utf-8")
        self.rules = parse(self.text)

    def test_combined(self):
        self.assertEqual(
            route("请核对图注、分组和去重记录", self.rules),
            ["count", "report", "sample"],
        )

    def test_execution(self):
        self.assertEqual(
            execution_tools("分组表对齐后做差异表达"),
            ["bio-sample-align", "bio-bulk-de"],
        )
        self.assertEqual(execution_tools("供体的细胞比例"), ["bio-cell-composition"])
        self.assertEqual(
            execution_tools("算 Cox 和 ROC"), ["bio-expression-roc", "bio-survival-cox"]
        )
        self.assertEqual(execution_tools("只读核对差异分析"), [])

    def test_outside(self):
        self.assertEqual(route("帮忙整理出差发票", self.rules), [])

    def test_boundaries(self):
        self.assertEqual(execution_tools("单细胞差异分析"), [])
        self.assertEqual(execution_tools("比较配对样本差异表达"), [])
        self.assertEqual(execution_tools("时间依赖Cox回归"), [])
        self.assertEqual(execution_tools("先讨论ROC"), [])
        self.assertEqual(execution_tools("计算ROC曲线"), ["bio-expression-roc"])
        self.assertEqual(execution_tools("使用Wilcoxon比较差异"), [])
        self.assertEqual(route("核对报告，不要改代码", self.rules), ["report"])

    def test_repeated(self):
        self.assertEqual(route("方案的任务依赖", self.rules), ["plan"])

    def test_unsafe(self):
        with self.assertRaises(ValueError):
            parse(self.text.replace('"分组"', '"../../x"'))

    def test_single_marker(self):
        with self.assertRaises(ValueError):
            parse(self.text + "\n" + self.text)
