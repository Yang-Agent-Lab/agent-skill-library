# Agent Skill Library · 通用技能库

面向智能体的可复用工作流程和命令行工具。当前包含生信分析执行、结果核查和技能维护。采用 [MIT 许可证](LICENSE)。

```sh
git clone https://github.com/Yang-Agent-Lab/agent-skill-library.git
cd agent-skill-library
python3 -B tests.py
```

[总入口](skills/skill-evolver/SKILL.md)按业务选择技能。[业务清单](businesses.json)目前只启用生信，其余业务以后通过新增独立目录接入。可复制整库或只使用某一个独立检查器。运行检查需要 Python 3.10+，优化环境使用 Python 3.12。库本身不依赖特定智能体平台。

## 生信业务

### 交付前复核

从 [交付前复核总入口](skills/bio-delivery-review/SKILL.md) 开始。检查器只读取指定副本，不启动分析、修改文档或外发。完整调用需要保留相邻的技能目录。若只有一份 Word，也可以直接运行；没有对应材料的检查会标记为缺证据。

```sh
# 终稿。自动识别目录中唯一的 Word 报告，以及标准图件和脚本目录
python3 -B skills/bio-delivery-review/scripts/check.py /path/to/bundle --stage final --format markdown

# 返修。清单指定原稿、返修稿、待核数字与底表等文件
python3 -B skills/bio-delivery-review/scripts/check.py /path/to/bundle --stage revision --config review.json
```

| 需要判断什么 | 入口 |
|---|---|
| 已批准的方案有没有漏项，是否拿错文件版本 | [交付清单和十项检查](skills/bio-delivery-review/references/checks.md) |
| 原批注是否保留、是否有回复，终稿是否残留修订 | [Word 返修复核](skills/bio-revision-review/SKILL.md) |
| PNG 和 PDF 是否成对，Word 正文有没有使用预期图片 | [图件复核](skills/bio-figure-review/SKILL.md) |
| 受试者是否重复计入、跨训练验证队列或交叉验证折 | [样本与验证设计复核](skills/bio-design-review/SKILL.md) |
| 报告和底表中的正负号、比例、显著性不等式以及舍入是否一致 | [报告数字复核](skills/bio-claim-review/SKILL.md) |

另外五项 [已有检查工具](#核对分析与报告) 同时参与。清单可以从 [示例](skills/bio-delivery-review/examples/review.json) 开始，按实际方案填写。明确冲突、人工待核和缺少依据分别呈现。请结合 [人工复核清单](skills/bio-delivery-review/references/manual.md) 查原始材料。即使所有机械项都未见异常，也不会自动批准交付。

从[生信工作流程](skills/bio-workflow/SKILL.md)进入。先核实任务范围、可用输入和独立统计单位，再按需调用工具。任务分配器只给建议，不自动运行分析。

### 执行分析

| 技能 | 适用输入 | 输出 |
|---|---|---|
| [表达矩阵与分组对齐](skills/bio-sample-align/SKILL.md) | 基因表达矩阵和样本信息，允许样本顺序不一致 | 对齐后的矩阵、两列分组表、完整样本表和摘要 |
| [双组差异表达](skills/bio-bulk-de/SKILL.md) | 两组独立样本。已预处理的 log2 芯片值用 limma，原始非负整数计数用 DESeq2 | 全量差异表、校正显著且满足效应阈值的基因表 |
| [表达与 ROC 验证](skills/bio-expression-roc/SKILL.md) | 独立的训练和验证队列、预先锁定的基因、适合比较的表达量 | 表达差异、Wilcoxon 检验、固定方向 AUC 和区间 |
| [细胞组成](skills/bio-cell-composition/SKILL.md) | 每个细胞或细胞核的唯一标识、供体、组别和类型 | 供体内比例和组别描述统计，不做组间推断 |
| [Cox 生存回归](skills/bio-survival-cox/SKILL.md) | 一位受试者一行，随访时间、事件和预设的数值协变量 | 风险比、置信区间、比例风险假设检验、事件数 |

Python 工具只需标准库。R 工具按分支安装相应依赖，limma、DESeq2 来自 Bioconductor，pROC、survival 来自 CRAN。测试程序会标记本机缺失的可选依赖。跳过的项目需在包含对应依赖的环境中单独验证。

### 从样本表到两组比较

先准备 UTF-8 格式的 matrix.csv（第一列 gene）和 metadata.csv（含 sample、group）。下面示例只适用于已经完成相应预处理的芯片值，两组名称为 Control 和 Treatment。阈值仅为命令示例。以库根为工作目录，使用全新的输出位置。

```sh
set -e
LIB="$PWD/skills"
python3 -B "$LIB/bio-sample-align/scripts/run.py" matrix.csv metadata.csv aligned
mkdir de-run
(
  cd de-run
  Rscript --vanilla "$LIB/bio-bulk-de/scripts/run.R" ../aligned/matrix.csv ../aligned/groups.csv Control Treatment chip 0.05 0.5
)
```

查看 de-run/results 下的两张表。外部验证用独立的新工作目录，先锁定训练集候选，再读取验证队列。不要把同一受试者的重复取样拆成独立样本。配对数据、需要校正批次的设计和复杂生存结局不适合直接套用以上示例。

### 核对分析与报告

按[检查清单](skills/bio-workflow/references/checklist.md)逐步核对。例如，先确认“唯一关系对”的定义，再比较报告和原表的数字。

| 工具 | 输入 | 结果与限制 |
|---|---|---|
| [代码检查](skills/bio-code-review/SKILL.md) | 代码副本目录 | 静态扫描可疑写入、封装和排版。仍需用真实输入验证 |
| [报告检查](skills/bio-report-review/SKILL.md) | Word 或 Markdown，可选章节规则 | 提示提前定名、批注、图序与文献编号等疑点，不看图像内容 |
| [表格计数](skills/bio-count-audit/SKILL.md) | CSV 或 TSV、唯一键和统计单位列 | 原始行、关系对、单位数、坏行和差额。单位映射另行核实 |
| [方法对照](skills/method-alignment/SKILL.md) | 从正文与代码提取的两组结构化规则 | 核验方法和参数，名单相同也可检出规则差异 |
| [输出冲突](skills/output-conflicts/SKILL.md) | 结构化的写入者与路径清单 | 规范化路径后判断冲突，不执行脚本 |

## 本机使用

在库根目录运行。支持技能目录的宿主可将 skills/skill-evolver 和 skills/bio-workflow 分别链接到技能搜索路径。其他宿主可直接读入口文件。

```sh
python3 -B skills/skill-evolver/scripts/library.py list
python3 -B skills/bio-workflow/scripts/route.py "检查图注、去重和封装函数"
python3 -B tests.py
```

## 优化与维护

### 每个技能的独立优化区

运行 `python3 -B skills/skill-evolver/scripts/lab.py scan` 即可登记技能。默认放在用户目录的 `.local/share/skill-evolver/lab/`，独立于仓库。第一次发现或源版本变化时，为每份技能保留基线和独立草稿，管理器本身只登记。重复扫描不会覆盖旧草稿。随库的命令使用本地文件锁，维护时需 macOS 或 Linux。

日常维护会优先选取新增及改动项，再轮转已经检查过的技能。默认每轮向宿主推荐两个专业技能，路由器另行评估。只有宿主有新旧行为对照及未用过的留出案例时才发布。未接入调度器时需手动触发。新脚本不会因为被发现就自动执行。

评测要分开看。任务描述能否选对阶段、是否推荐正确工具、工具得到的结果是否正确是三项不同检查。旧错题适合复查，不可继续充当未见样例。

### 运行本地优化器

```sh
python3.12 -m venv "$HOME/.local/share/skill-evolver/runtime"
PY="$HOME/.local/share/skill-evolver/runtime/bin/python"
"$PY" -m pip install -r requirements-optimizer.txt
"$PY" -B skills/skill-evolver/scripts/daily.py
```

默认仅评测。添加 --apply 可启用本地修改，添加 --bank 和已授权的记忆库名可请求本机只读召回，记忆服务可选。运行产物和备份在库外的私有目录，支持 SKILL_EVOLVER_STATE 指定位置。恢复最近一次升级使用 `python3 -B skills/skill-evolver/scripts/library.py rollback bio-workflow`。

当前实际集成 [GEPA](https://github.com/gepa-ai/gepa)，采用本地候选生成器，只从预设词表补充开发任务中遗漏的分配词，不需要付费模型。验证集选择候选，独立留出集判定是否采用。评分要求每条任务的全部步骤集合完全匹配。先检查回归再应用小改动，应用后测试失败则退回旧版。已用于发布判断的题目只能回归，不能反复当新留出题。新增评估集用 --cases 指定，结构见[合成示例](skills/bio-workflow/evals.json)。

记忆召回只产生主题统计。由宿主将有明确依据的真实经验整理为脱敏案例或技能候选。其他子技能的文字更新采用[进化规程](skills/skill-evolver/references/evolution.md)，要求宿主提供可核验的独立对照。宿主负责调度与报告，复制本库不会自动安装定时任务。

## 维护边界

参考 [AutoSkill](https://github.com/ECNU-ICALK/AutoSkill) 的经验查重、[ECC](https://github.com/affaan-m/ECC/blob/main/skills/continuous-learning-v2/SKILL.md) 的适用范围和 [pskoett](https://github.com/pskoett/pskoett-ai-skills) 的纠错流程。上述三者只借鉴思路，不作为运行依赖。个人偏好和未脱敏项目材料留在私有环境。上传前检查拟提交差异，禁止上传客户资料、凭据、原始记忆或执行日志。
