#!/usr/bin/env python3
import argparse, json, re, sys, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def check(path, rules):
    findings = []
    coverage = {
        "text": "checked",
        "comments_revisions": "unknown",
        "figure_numbers": "unknown",
        "narrative": "unknown",
        "placeholders": "checked",
        "references": "partial",
        "images_and_science": "not_checked",
    }

    def add(kind, location, detail):
        findings.append({"type": kind, "location": location, "detail": detail})

    suffix = path.suffix.lower()
    if suffix == ".docx":
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read("word/document.xml"))
            names = set(z.namelist())
            coverage["comments_revisions"] = "checked"
            if "word/comments.xml" in names and list(
                ET.fromstring(z.read("word/comments.xml")).iter(W + "comment")
            ):
                add("comments", "document", "存在批注，请人工检查处理状态")
            if any(
                next(root.iter(W + x), None) is not None
                for x in ("ins", "del", "moveFrom", "moveTo")
            ):
                add("revisions", "document", "存在修订，请人工检查")
            paragraphs = []
            parents = {child: parent for parent in root.iter() for child in parent}
            for p in root.iter(W + "p"):
                ancestor = parents.get(p)
                in_table = False
                while ancestor is not None:
                    if ancestor.tag == W + "tbl":
                        in_table = True
                        break
                    ancestor = parents.get(ancestor)
                text = "".join(t.text or "" for t in p.iter(W + "t"))
                style = p.find("./" + W + "pPr/" + W + "pStyle")
                heading = style is not None and bool(
                    re.search(r"heading|标题", style.get(W + "val", ""), re.I)
                )
                tab = next(p.iter(W + "tab"), None) is not None
                paragraphs.append((text, heading, in_table, tab))
    elif suffix in (".md", ".markdown"):
        paragraphs = [
            (
                x.strip(),
                bool(re.match(r"^#{1,6}\s", x)),
                x.strip().startswith("|"),
                "\t" in x,
            )
            for x in path.read_text(encoding="utf-8").splitlines()
            if x.strip()
        ]
    else:
        raise ValueError("仅支持 DOCX 或 Markdown")
    section = ""
    seen_fig = []
    cited = set()
    entries = set()
    in_refs = False
    validated = False
    ref_heads = [
        i
        for i, (t, h, table, tab) in enumerate(paragraphs)
        if not table
        and not tab
        and re.fullmatch(r"(?:#+\s*)?(?:参考文献|references)\s*", t, re.I)
    ]
    ref_start = ref_heads[-1] if ref_heads else None
    citation_count = 0
    validation_seen = False
    narrative = rules.get("narrative", {})
    starts = narrative.get("start_sections", [])
    active = not starts
    if not isinstance(starts, list) or any(
        not isinstance(s, str) or not s.strip() for s in starts
    ):
        raise ValueError("invalid start sections")
    if narrative.get("validation_sections") and narrative.get("early_phrases"):
        coverage["narrative"] = "partial"
    for i, (text, heading, table, tab) in enumerate(paragraphs, 1):
        loc = "段落 {}".format(i)
        if table:
            continue
        toc = tab or bool(re.search(r"\s{2,}\d+\s*$", text))
        if toc:
            continue
        in_refs = ref_start is not None and i - 1 > ref_start
        plain = re.sub(r"^#+\s*", "", text).strip()
        heading = (
            heading
            or bool(re.match(r"^\d+(?:\.\d+)+\s+\D", plain))
            or (i - 1 == ref_start)
        )
        if heading:
            section = re.sub(r"^#+\s*", "", text).strip()
            if any(section.startswith(s) for s in starts):
                active = True
            if any(x in section for x in narrative.get("validation_sections", [])):
                validation_seen = True
                validated = True
            continue
        if any(x in section for x in narrative.get("validation_sections", [])):
            validated = True
        if (
            coverage["narrative"] == "partial"
            and active
            and not validated
            and not re.search(r"方法|目录|材料", section)
            and any(x in text for x in narrative["early_phrases"])
        ):
            add("early_naming", loc, "验证章节之前出现指定短语，请人工判断是否提前定名")
        if re.search(r"待补充|待填写|\bTODO\b|\bTBD\b|占位符", text, re.I):
            add("placeholder", loc, "疑似内部占位内容")
        for m in re.finditer(r"^\s*(?:图\s*|Figure\s*)(\d+)(?![\d.])", text, re.I):
            seen_fig.append((int(m.group(1)), loc))
        if in_refs:
            m = re.match(r"^\s*\[(\d+)\]", text)
            if m:
                entries.add(int(m.group(1)))
        else:
            for m in re.finditer(r"\[(\d+)(?:\s*[-–]\s*(\d+))?\]", text):
                citation_count += 1
                a = int(m.group(1))
                b = int(m.group(2) or a)
                if a <= b and b - a <= 100:
                    cited.update(range(a, b + 1))
    coverage["figure_caption_count"] = len(seen_fig)
    coverage["figure_numbers"] = "partial" if seen_fig else "unknown"
    coverage["citation_count"] = citation_count
    coverage["reference_entry_count"] = len(entries)
    coverage["validation_section_recognized"] = validation_seen
    if not validation_seen or not active:
        coverage["narrative"] = "unknown"
    # Captions are identified by paragraph position, not images.
    nums = [x for x, _ in seen_fig]
    for j, (n, loc) in enumerate(seen_fig):
        if n in nums[:j]:
            add("figure_duplicate", loc, "图号重复出现，请区分图注与正文引用")
        elif j and n < max(nums[:j]):
            add("figure_order", loc, "图号出现顺序异常，请人工确认")
    if nums:
        missing = (
            sorted(set(range(1, max(nums) + 1)) - set(nums))
            if max(nums) <= 10000
            else []
        )
        if missing:
            add(
                "figure_missing",
                "document",
                "疑似缺少图号：" + ", ".join(map(str, missing[:30])),
            )
    if not entries or not citation_count:
        coverage["references"] = "unknown"
    else:
        if cited - entries:
            add("reference_missing", "document", "存在正文编号无对应文献条目")
        if entries - cited:
            add("reference_uncited", "document", "存在文献条目未在正文编号引用")
    return {
        "status": "review"
        if findings
        else "unknown"
        if "unknown" in coverage.values()
        else "checked",
        "coverage": coverage,
        "findings": findings[:100],
        "findings_truncated": len(findings) > 100,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("file")
    p.add_argument("--rules")
    a = p.parse_args()
    try:
        rules = json.loads(Path(a.rules).read_text(encoding="utf-8")) if a.rules else {}
        result = check(Path(a.file), rules)
    except (
        OSError,
        ValueError,
        KeyError,
        ET.ParseError,
        zipfile.BadZipFile,
        TypeError,
    ) as e:
        result = {
            "status": "error",
            "coverage": {},
            "findings": [
                {"type": "input_error", "location": "input", "detail": type(e).__name__}
            ],
        }
    print(json.dumps(result, ensure_ascii=False))
    return 1 if result["status"] == "error" else 0


if __name__ == "__main__":
    sys.exit(main())
