from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from route import ENTRY, parse, route, execution_tools, review_tools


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

    def test_general_review_requests(self):
        for request in (
            "帮我review一下",
            "老师要审核了，帮我把生信项目过一遍",
            "交付前检查差异分析",
        ):
            self.assertEqual(execution_tools(request), [])
            self.assertEqual(
                review_tools(request, route(request, self.rules))[0],
                "bio-delivery-review",
            )
        self.assertNotIn("bio-delivery-review", review_tools("preview", []))

    def test_outside(self):
        self.assertEqual(route("帮忙整理出差发票", self.rules), [])

    def test_technical_terms_in_context(self):
        self.assertEqual(route("原始计数做差异表达", self.rules), ["method"])
        self.assertEqual(route("程序找不到依赖包", self.rules), ["code"])
        self.assertEqual(route("不用的结果怎么归档", self.rules), ["delivery"])
        self.assertEqual(route("润色合同", self.rules), [])
        self.assertEqual(route("核对表达矩阵与样本的对应关系", self.rules), ["sample"])

    def test_review_is_not_execution(self):
        text = "只核对报告里的筛选方法和实际代码是否一致"
        checks = review_tools(text, route(text, self.rules))
        self.assertIn("method-alignment", checks)
        self.assertIn("bio-code-review", checks)
        self.assertIn("bio-report-review", checks)
        self.assertEqual(execution_tools(text), [])
        self.assertIn("output-conflicts", review_tools("脚本重名覆盖", ["code"]))

    def test_boundaries(self):
        for request, skill in [
            ("交付前质量检查，核对差异表达", "bio-delivery-review"),
            ("返修稿批注是否逐条回复", "bio-revision-review"),
            ("检查图件和原图匹配", "bio-figure-review"),
            ("复核验证集是否存在泄漏", "bio-design-review"),
            ("报告 AUC 与底表是否一致", "bio-claim-review"),
        ]:
            with self.subTest(request=request):
                self.assertEqual(execution_tools(request), [])
                self.assertIn(skill, review_tools(request, route(request, self.rules)))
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
