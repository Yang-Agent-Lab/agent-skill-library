"""Deterministic, inspectable routing. The supplied text is never logged."""

import json
from pathlib import Path
import re
import sys

ENTRY = Path(__file__).resolve().parents[1] / "SKILL.md"
SECTION = re.compile(
    r"(?<=<!-- routing:start -->\n\x60\x60\x60json\n).*?(?=\n\x60\x60\x60\n<!-- routing:end -->)",
    re.S,
)
STAGES = set("plan sample count method figure report code delivery".split())


def parse(text):
    matches = SECTION.findall(text)
    if len(matches) != 1:
        raise ValueError("Expect exactly one routing section")
    data = json.loads(matches[0])
    if set(data) != STAGES:
        raise ValueError("Unknown stages")
    for terms in data.values():
        if not isinstance(terms, list) or not terms or len(terms) > 80:
            raise ValueError("Invalid term count")
        if any(
            not isinstance(t, str)
            or not re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9-]{2,16}", t)
            for t in terms
        ):
            raise ValueError("Unsafe term")
    return data


def positive_intent(text):
    # Avoid stripping nouns like “不用的文件” or “不需要的结果”.
    return re.sub(
        r"(?:不要|别动|别改|不用|不需要|无需|跳过|不运行|不执行|禁止)(?!的)[^，,。；;\n]*",
        "",
        text,
    )


# Technical context before literal matches. A stage is not permission to execute.
CONTEXT = {
    "plan": r"步骤|开跑前|任务拆解|前置|分析顺序|准备.{0,6}(?:材料|文件|数据)|流程安排|怎么排|先做什么|分工|缺什么材料|先后",
    "sample": r"受试者|采血|重复取样|统计单位|独立(?:的人|患者|病人|个体|重复)|按(?:患者|人|细胞)|病例.{0,8}对照|样本量|测序深度|表达尺度|队列分组|分错组|组别|矩阵.{0,6}(对齐|列名)|对齐.{0,5}矩阵|细胞组成|细胞比例|每位患者|来源于谁|同一个人|患者.{0,6}细胞",
    "count": r"不重复|去掉重复|剔重|不同的.{0,5}(?:基因|节点|药物|患者)|(?:去掉|删除).{0,4}重复|重复.{0,12}(?:剩|去掉|几条|总数|条数|数量)|行数|多少(?:个|人|条|名|种|对)|几(?:份|条|个|人|种)|总人数|合并同名|数目对不上|差一(?:个|行)|数一数|唯一关系",
    "method": r"建模|交叉验证|生存分析|差异(?:表达|分析)|富集分析|显著性|校正.{0,4}[Pp]值|回归|风险比|比例风险|多重比较|统计检验|辨别能力|区分效能|折数|置信区间|(?<![a-z])(?:roc|auc|limma|deseq2|lasso|fdr|log2?fc|svm|gsea|wilcox)(?![a-z])",
    "figure": r"热图|散点图|气泡图|气泡大小|柱状图|折线图|韦恩图|图片|图中|图里|图上|横轴|纵轴|字号|配色|颜色|像素|分辨率|字体大小|标签.{0,5}(?:挤|重叠|压住)|漏画|星号|显著性标记",
    "report": r"引用(?:的|了|是否|文献|范围)|引文|参考资料|论文.{0,5}(?:支持|出处)|文稿|章节|结论|文字说明|这段|这句|措辞|润色|改写|语病|段落|叙事|目录页|修订|提前.{0,6}基因",
    "code": r"命令行|程序|依赖包|安装包|加载失败|报错|封装|找不到.{0,6}文件|写死|绝对路径|路径配置|运行入口|复跑|覆盖.{0,4}(?:文件|结果|输出)|(?<![a-z])(?:rscript|python)(?![a-z])",
    "delivery": r"压缩包|交件|交稿|脱敏|发给客户|外发|审阅版(?!面)|正式版|交付包|清洁版|结题|旧版结果|整理.{0,5}文件夹",
}


def route(text, rules):
    text = positive_intent(text)
    if re.search(
        r"合同|报销单|发票|求职信|请假条|翻译|译成|英文怎么说", text
    ) and not re.search(r"生信|基因|组学|单细胞", text):
        return []
    # Disambiguate input scale, software dependencies and citations of temp paths.
    text = re.sub(r"原始计数|计数矩阵", "原始读数", text)
    text = re.sub(r"依赖(?:包|库|模块|版本)|安装依赖|软件依赖", "软件报错", text)
    text = re.sub(r"引用(?:了)?(?:临时目录|路径|文件)", "代码路径", text)
    text = re.sub(r"这段(?=分析|代码|脚本|程序)", "", text)
    if re.search(r"程序|代码|脚本|运行|环境", text) and not re.search(
        r"方案|步骤|前后依赖", text
    ):
        text = text.replace("依赖", "软件报错")
    stages = {
        stage
        for stage, terms in rules.items()
        if any(
            re.search(r"(?<![A-Za-z])" + re.escape(term) + r"(?![A-Za-z])", text, re.I)
            if term.isascii()
            else term.casefold() in text.casefold()
            for term in terms
        )
    }
    # Compute additional signals per clause. Incidental nouns like "组别颜色"
    # must not send a formatting-only request to a sample analysis.
    for clause in re.split(r"[，。；;、\n]", text):
        hints = {
            key for key, regex in CONTEXT.items() if re.search(regex, clause, re.I)
        }
        if "figure" in hints and not re.search(
            r"配对|统计单位|重复取样|表达尺度|分错组", clause
        ):
            hints.discard("sample")
        if (
            "report" in hints
            and re.search(r"这句|这段", clause)
            and not re.search(r"写|文|改|表述|表达|描述|措辞|结果", clause)
        ):
            hints.discard("report")
        stages.update(hints)
    if (
        "figure" in stages
        and re.search(r"显著性(?:标记|星号|符号)", text)
        and not re.search(r"阈值|检验方法", text)
    ):
        stages.discard("method")
    if (
        "method" in stages
        and re.search(r"与方案是否一致|符合方案", text)
        and not re.search(r"拆解|先后", text)
    ):
        stages.discard("plan")
    if (
        stages == {"report", "method"}
        and re.search(r"措辞|改写|润色|写得", text)
        and not re.search(r"比较|计算|重做|重算|核对", text)
    ):
        stages.discard("method")
    return sorted(stages)


def review_request(text):
    return bool(
        re.search(
            r"交付前|送审前|质检|(?<![a-z])review(?![a-z])|复核|复查|核对|核查|检查|审核|验收|返修|查错|查漏|审稿|对账|抽查|是否一致|过一遍",
            text,
            re.I,
        )
    )


def review_tools(text, stages):
    """Retrieve existing review tools independently of execution suggestions."""
    tools = []
    text = positive_intent(text)
    if (
        "delivery" in stages
        or re.search(
            r"交付前|送审前|全套|全流程|整套|整体质检|质量检查|生信项目|老师.{0,6}审核",
            text,
        )
    ) and review_request(text):
        tools.append("bio-delivery-review")
    if re.search(r"批注|修订|回复|返修稿|清洁稿|清洁版", text):
        tools.append("bio-revision-review")
    if "figure" in stages or re.search(r"图件|图表|[Dd][Pp][Ii]|嵌图|缺图|配图", text):
        tools.append("bio-figure-review")
    if ("sample" in stages and review_request(text)) or re.search(
        r"泄漏|重叠患者|独立单位|重复采样|重复测量|交叉验证折", text
    ):
        tools.append("bio-design-review")
    if re.search(r"底表|原表|对账|数值|数字|舍入|四舍五入|抄错", text):
        tools.append("bio-claim-review")
    if "count" in stages:
        tools.append("bio-count-audit")
    if "report" in stages:
        tools.append("bio-report-review")
    if "code" in stages:
        tools.append("bio-code-review")
    if re.search(r"覆盖|重名|同名输出|写入冲突", positive_intent(text)):
        tools.append("output-conflicts")
    if "method" in stages and re.search(
        r"对照|一致|对得上|相符|报告|代码|实际|对不上", text
    ):
        tools.append("method-alignment")
    if not tools and re.search(r"(?<![a-z])review(?![a-z])", text, re.I):
        tools.append("bio-delivery-review")
    return tools


def execution_tools(text):
    """Suggest compatible tools only. Never initiate an analysis."""
    if review_request(text):
        return []
    rules = {
        "bio-sample-align": r"样本对齐|分组表|样本顺序|列错位|样本映射",
        "bio-bulk-de": r"差异表达|差异分析|limma|deseq2",
        "bio-expression-roc": r"表达验证|单基因验证|(?<![a-z])(?:roc|auc)(?![a-z])",
        "bio-cell-composition": r"细胞比例|亚群比例|细胞组成|细胞占比|供体比例",
        "bio-survival-cox": r"(?<![a-z])cox(?![a-z])|生存回归|比例风险|预后回归",
    }
    if re.search(
        r"不(?:要|用|必|运行|执行)|禁止|仅检查|只读|只检查|只改|别动|只看|不要跑|只讨论|先讨论|只核对",
        text,
    ):
        return []
    result = [name for name, pattern in rules.items() if re.search(pattern, text, re.I)]
    if re.search(
        r"配对|重复测量|纵向|校正批次|调整批次|多因素|单细胞|单核|空间转录", text
    ):
        result = [n for n in result if n not in {"bio-bulk-de", "bio-expression-roc"}]
    if re.search(r"配对|重复测量|纵向|时间依赖|时变|竞争风险", text):
        result = [
            n for n in result if n not in {"bio-sample-align", "bio-survival-cox"}
        ]
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: route.py TASK")
    result = route(sys.argv[1], parse(ENTRY.read_text(encoding="utf-8")))
    tools = execution_tools(sys.argv[1])
    checks = review_tools(sys.argv[1], result)
    print(
        json.dumps(
            {
                "steps": result,
                "suggestions": tools,
                "checks": checks,
                "needs_review": not (result or tools or checks),
            }
        )
    )
