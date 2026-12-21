---
name: bio-sample-align
description: 按样本 ID 对齐表达矩阵和分组表；检查重复样本、独立统计单位、缺失及非有限数值。
---

# bio-sample-align

按样本 ID 对齐表达矩阵和分组表；检查重复样本、独立统计单位、缺失及非有限数值。

输入均为 UTF-8 CSV。输出目录必须不存在，程序离线运行。失败时检查输入，不按位置推测样本或分组。

## 命令

```sh
python3 scripts/run.py matrix.csv metadata.csv output_dir
```

## 输入与输出

矩阵首列为 gene，其余列为样本 ID；元数据包含 sample、group，可选 donor。输出 matrix.csv、metadata.csv、groups.csv 和 summary.json；groups.csv 仅包含 sample、group 两列，可供 bio-bulk-de 和 bio-expression-roc 使用，样本顺序与矩阵一致。一个 donor 只能对应一个样本。

## 提示词示例

“请用 bio-sample-align 检查 matrix.csv 和 metadata.csv，输出到新的 aligned_results 目录，并按矩阵样本顺序导出。”

## 测试

在技能目录运行 `python3 -B -m unittest discover -s tests`。
