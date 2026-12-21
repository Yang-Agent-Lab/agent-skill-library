---
name: bio-cell-composition
description: 按供体计算细胞亚群比例，补齐缺失亚群并输出组描述统计；不以细胞数作为样本数。
---

# bio-cell-composition

按供体计算细胞亚群比例，补齐缺失亚群并输出组描述统计；不以细胞数作为样本数。

输入均为 UTF-8 CSV。输出目录必须不存在，程序离线运行。失败时检查输入，不按位置推测样本或分组。

## 命令

```sh
python3 scripts/run.py cells.csv output_dir
```

## 输入与输出

输入列为 cell、donor、group、cell_type。输出 donor_proportions.csv、group_summary.csv、summary.json；比较仅作描述统计，不进行显著性检验。每个供体各亚群比例以该供体所有细胞为分母。

## 提示词示例

“请用 bio-cell-composition 分析 cells.csv，按 donor 计算各 cell_type 比例并补零，输出到新的 composition_results 目录。”

## 测试

在技能目录运行 `python3 -B -m unittest discover -s tests`。
