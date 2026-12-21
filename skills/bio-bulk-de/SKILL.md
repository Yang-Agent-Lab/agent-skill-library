---
name: bio-bulk-de
description: 对明确尺度的双组表达矩阵运行 limma 或 DESeq2 差异分析。
---

# 双组差异表达

适用于独立样本的两组比较。预处理后的 log2 芯片表达选择 `chip`，原始非负整数计数选择 `counts`；运行前由使用者核实尺度，脚本不自动转换或猜测。芯片分支使用 limma，计数分支使用 DESeq2。输出方向为病例组减对照组。此入口不处理配对、批次或其他协变量。

提示词示例：请使用已完成 log2 预处理的芯片矩阵，比较 Treatment 对 Control，按校正 P < 0.05 且 |log2FC| > 0.5 筛选，并保留完整结果表。

输入矩阵 CSV 首列名为 `gene`，其余列为样本；分组 CSV 仅含 `sample,group` 两列。基因和样本名不能重复，矩阵与分组样本集合必须一致；脚本按样本 ID 重排。每组至少两个样本。指定的组名须与分组文件完全一致。

```bash
Rscript --vanilla /path/to/bio-bulk-de/scripts/run.R matrix.csv groups.csv Control Treatment chip 0.05 0.5
```

参数依次为矩阵、分组、对照、病例、尺度、校正 P 阈值、绝对 log2FC 阈值。使用严格小于和大于筛选，缺失结果不会进入显著表。运行目录下创建 `results/all.csv` 和 `results/significant.csv`，存在 `results` 即停止，原始输入只读。需安装对应的 R 包。运行合成测试：`python3 -m unittest discover -s /path/to/bio-bulk-de/tests -v`，缺包的分支会报告跳过；R 环境使用非默认库时应通过 `R_LIBS_USER` 明确指定。

所有标识按字符读取，保留前导零；空值和首尾空白不接受。
