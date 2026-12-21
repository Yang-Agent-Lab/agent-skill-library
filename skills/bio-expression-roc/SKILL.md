---
name: bio-expression-roc
description: 按训练集确定方向，评估候选基因在训练集与验证集的表达和 ROC。
---

# 表达与 ROC 验证

对每个预先选定的候选基因，计算两组的病例减对照中位数差、双侧 Wilcoxon P、ROC AUC 和 DeLong 95% 区间。训练集中位数差的正负确定 ROC 方向，验证集沿用这一方向；验证方向相反时 AUC 可以低于 0.5。训练组中位数相同无法确定方向，脚本停止。候选基因应在进入外部验证前锁定；此入口不训练联合模型，也不校正多个基因检验。

提示词示例：请对已锁定的候选基因比较两组表达，并按训练集方向计算外部验证队列的 AUC 和区间，不根据验证结果翻转方向。

两套表达矩阵 CSV 首列为 `gene`，其余列为样本；对应分组 CSV 仅含 `sample,group`。每套样本唯一且集合一致，脚本按 ID 重排；两组各至少两个独立样本。候选文本每行一个基因，须在两套矩阵中均存在且不重复。

```bash
Rscript --vanilla /path/to/bio-expression-roc/scripts/run.R train.csv train_groups.csv validation.csv validation_groups.csv candidates.txt Control Case
```

输出 `results/expression_roc.csv`；已存在 `results` 时停止，输入只读。需要 R 包 pROC。运行合成测试：`python3 -m unittest discover -s /path/to/bio-expression-roc/tests -v`；缺少 pROC 时明确跳过。非默认 R 库可通过 `R_LIBS_USER` 指定。

所有标识按字符读取，保留前导零；空值和首尾空白不接受。
训练集和验证集的样本 ID 不能交叉。本地编号重复时，先人工确认样本独立，再分别添加前缀。
