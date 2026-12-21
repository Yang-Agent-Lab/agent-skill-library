---
name: output-conflicts
description: 检查结构化写入清单中的多写入者路径冲突。
---

需要检查结构化写入清单中的多写入者路径冲突时使用。输入 JSON 文件，执行 `python3 scripts/check.py <JSON>`；输出 JSON 检查结果。脚本只读输入，不检查任意源码或推断未提供的信息。

输入示例：`{"writes":[{"writer":"agent-a","cwd":"work","path":"../output/a.txt"},{"writer":"agent-b","path":"output/a.txt"}]}`。路径相对于共同根目录，cwd 默认为根目录；绝对路径和越出根目录的路径被拒绝。输出 `conflicts` 和 `errors`；仅按词法规范化，不解析符号链接或检测目录与子文件的层级冲突。

输入无效或路径越界时 exit code 为 1；输入有效时为 0，即使存在冲突也是 0，必须检查 `conflicts`。
