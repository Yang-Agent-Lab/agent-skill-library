---
name: bio-count-audit
description: 对本地 CSV 或 TSV 进行去重、分母和统计单位计数检查。
---

# 表格计数检查

运行 `python3 -B scripts/check.py <CSV或TSV> --key 列名`，关系对可以重复传入 `--key`。可选 `--expect-rows N`、`--expect-unique N`、`--unit 列名 --expect-units N`。读取 UTF-8（可带 BOM），自动识别逗号或制表符。

JSON 区分原始数据行、键完整的行、唯一键或关系对、独立单位、坏行、缺失键和重复键。单位数按全部结构完整行统计，键缺失的行也可计入单位数；空白不作为键或单位。未指定单位时单位数为 null，不等同于零。预期值不符及无法解析的输入标为 error；重复键、缺失项、坏行标为 warning，需结合业务核实。工具不输出路径、列名或原始数据值；检查不能证明患者映射正确，也不能确定重复是否合理。
