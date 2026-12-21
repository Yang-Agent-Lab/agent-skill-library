---
name: method-alignment
description: 比较报告与实际执行的筛选方法。
---

需要比较报告与实际执行的筛选方法时使用。输入 JSON 文件，执行 `python3 scripts/check.py <JSON>`；输出 JSON 检查结果。脚本只读输入，不检查任意源码或推断未提供的信息。

输入示例：`{"report":{"method":"top-k","k":2},"executed":{"method":"relative-max","threshold":0.5}}`。两侧使用一致字段表示方法和参数；输出 `status`、`differences` 和缺失字段。缺少方法或参数为 unknown；已知字段有差异时标 different，即使名单相同也如此。比较是结构化字段的精确比较，不推断语义等价。

`top-k` 必须提供正整数 `k`；`relative-max` 必须提供 0 到 1 之间的有限数值 `threshold`。缺失或无效参数记为 unknown；已知字段不同优先报告 different，并同时列出缺项。其他方法的必要参数由输入方明确提供。
