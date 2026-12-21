---
name: bio-claim-review
description: 将 Word 或 Markdown 报告中的指定数字逐项对照 CSV 或 TSV 底表，检查错行、误抄、比例、正负号、舍入和显著性不等式。
---

# 报告数字对账

用于回答“这个数字能从表里找到吗”。先确认核对的是同一组、同一时间点、同一统计单位。仅检查有明确定位的数字，不能由一项推断全篇。

运行 `python3 -B scripts/check.py 报告.docx claims.json`。JSON 为数组，表格路径相对 JSON 所在目录。仅接受目录内的 CSV、TSV。匹配区分大小写。按原表中的字符串写 where，多列共同定位一行，不用行号猜测。

```json
[
  {"table":"scores.csv","where":{"group":"A","endpoint":"test"},"column":"auc","anchor":"验证组 A 的 AUC 为","digits":3},
  {"table":"scores.csv","where":{"group":"B"},"column":"rate","anchor":"B 组阳性率","digits":1,"percent":true},
  {"table":"scores.csv","where":{"group":"A"},"column":"p_adj","anchor":"校正 P","operator":"<"}
]
```

anchor 是数字之前的固定文字，不含比较符号。紧接数字或比较符号，单段中识别。Word 表格单元格按段落处理，不跨格拼接。默认等号，支持 <、>、≤、≥、<=、>=。只有等值可指定 digits 表示按十进制四舍五入至指定小数位后比较，默认精确比较。percent 为真时将 0–1 比例换算成百分数，报告应有百分号。千分位、区间和无法确定的格式留给人工。

结果按清单序号与报告段落定位。block 表示在指定映射下出现明确冲突，先查映射再改文字。unknown 表示锚点、底表或统计值缺失，review 表示存在多解或格式需要人工核对。不会改稿，不能替代核查单位、方法、分母和科学解释。
