---
name: bio-revision-review
description: 交付前检查 Word 返修稿和最终清洁稿的批注、回复线程与修订痕迹。
---

使用 Python 3.10+：`python3 -B scripts/check.py current.docx --stage revision --original original.docx`；最终清洁稿改用 `--stage final`。程序只读文件，输出 JSON，不输出批注内容、身份或路径。clear 仅表示指定机械检查没有发现问题，不能代表内容通过。

返修稿应提供原稿；逐条核对原批注、回复与修改是否对应，保留批注且不标为已解决。检查实际回复是否回应意见、数值是否与正文一致，逐条检查要求的真实修改截图；脚本不能判断回复实质或截图真实性。线程格式不完整时人工检查 Word，unknown 或 review 不可当作通过。最终稿检查清除真实批注及修订后，再在 Word 中人工检查显示、图片和内容。
