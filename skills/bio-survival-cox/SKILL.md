---
name: bio-survival-cox
description: 对独立受试者开展固定协变量 Cox 比例风险回归及比例风险假设检查。
---

# Cox 生存分析

每行一个独立受试者。CSV 必须包含 `id,time,event`，随访时间严格大于 0，结局只允许 0（删失）或 1（事件）。其余指定列须为数值型固定协变量。分类变量由使用者预先设置参考组并编码为指示变量，连续变量的 HR 对应输入数值增加 1 个单位；单位和参考组须由使用者明确记录。本工具不进行自动筛选或个体医疗决策。

```sh
Rscript --vanilla scripts/run.R cohort.csv output_dir age treatment_indicator
```

输入为 UTF-8 CSV，输出目录必须不存在。输出 `coefficients.csv`（HR、95% CI、P）、`ph_test.csv` 和 `summary.csv`（纳入人数、事件数及协变量）；PH 检验使用 `survival::cox.zph`。模型异常、变量缺失、矩阵秩亏或不收敛会报错。依赖 R 的 survival 包，离线运行。

可复制的请求示例：“使用 bio-survival-cox 分析 cohort.csv，age 以年为单位，treatment_indicator 中 0 为对照、1 为治疗，将结果写入新的 cox_results 目录。”
