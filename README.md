# Agent Skill Library · 通用技能库

面向智能体的可复用工作流程和本地检查工具。第一批工具聚焦生信交付，支持直接用命令行运行。采用 [MIT 许可证](LICENSE)。

```sh
git clone https://github.com/Yang-Agent-Lab/agent-skill-library.git
cd agent-skill-library
python3 -B tests.py
```

[总入口](skills/skill-evolver/SKILL.md)按业务选择技能。[业务清单](businesses.json)目前只启用生信，其余业务以后通过新增独立目录接入。可复制整库或只使用某一个独立检查器。运行检查需要 Python 3.10+，优化环境使用 Python 3.12。库本身不依赖特定智能体平台。

## 生信业务

从[生信工作流程](skills/bio-workflow/SKILL.md)进入。先说任务和现有材料，例如“核对报告里按关系对去重的结果，检查两套脚本有没有覆盖同名图”。使用者按[检查清单](skills/bio-workflow/references/checklist.md)确认任务范围，再按需调用以下工具。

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
