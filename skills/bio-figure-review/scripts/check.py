#!/usr/bin/env python3
import argparse, hashlib, json, os, struct, sys, zipfile, xml.etree.ElementTree as ET, zlib
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("root")
p.add_argument("--report")
p.add_argument("--min-dpi", type=float, default=0)
findings = []
coverage = {
    "scope": "递归扫描非隐藏、非归档目录中的 PNG 和 PDF；不跟随符号链接",
    "png": 0,
    "pdf": 0,
    "pairs": 0,
    "report_references": 0,
    "report_extras": 0,
    "skipped_symlinks": 0,
    "images": [],
}


def add(code, location, detail):
    findings.append(dict(code=code, location=location, detail=detail))


def main():
    try:
        a = p.parse_args()
        root = Path(a.root)
        if (
            root.is_symlink()
            or not root.is_dir()
            or not (0 <= a.min_dpi < float("inf"))
        ):
            raise ValueError("无效目录或 DPI")
        files = {}
        hashes = {}
        for base, dirs, names in os.walk(root, followlinks=False):
            for d in dirs:
                if (Path(base) / d).is_symlink() and not d.startswith("."):
                    coverage["skipped_symlinks"] += 1
                    add(
                        "symlink",
                        (Path(base) / d).relative_to(root).as_posix(),
                        "拒绝符号链接目录",
                    )
            dirs[:] = [
                d
                for d in dirs
                if not d.startswith(".")
                and d.lower()
                not in ("archive", "_archive", "unuse", "99_archive", "logs", "scratch")
                and not (Path(base) / d).is_symlink()
            ]
            for name in names:
                f = Path(base) / name
                rel = f.relative_to(root).as_posix()
                if name.startswith(".") or f.suffix.lower() not in (".png", ".pdf"):
                    continue
                if f.is_symlink():
                    coverage["skipped_symlinks"] += 1
                    add("symlink", rel, "拒绝符号链接")
                    continue
                ext = f.suffix.lower()
                coverage[ext[1:]] += 1
                files.setdefault(
                    (str(f.relative_to(root).with_suffix("")), ext), []
                ).append(f)
                try:
                    with f.open("rb") as stream:
                        data = stream.read(128 * 1024 * 1024 + 1)
                    if len(data) > 128 * 1024 * 1024:
                        raise ValueError("文件超过检查大小限制")
                    if ext == ".pdf":
                        if (
                            not data.startswith(b"%PDF-")
                            or b"%%EOF" not in data[-1024:]
                        ):
                            raise ValueError("PDF 头或结尾缺失")
                    else:
                        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
                            raise ValueError("PNG 签名无效")
                        pos = 8
                        width = height = 0
                        dpi = None
                        ended = False
                        idat = b""
                        while pos + 12 <= len(data):
                            n = struct.unpack(">I", data[pos : pos + 4])[0]
                            typ = data[pos + 4 : pos + 8]
                            chunk = data[pos + 8 : pos + 8 + n]
                            end = pos + 12 + n
                            if (
                                end > len(data)
                                or zlib.crc32(typ + chunk) & 0xFFFFFFFF
                                != struct.unpack(">I", data[pos + 8 + n : end])[0]
                            ):
                                raise ValueError("PNG 数据块损坏")
                            if typ == b"IHDR":
                                width, height = struct.unpack(">II", chunk[:8])
                            if typ == b"pHYs" and len(chunk) == 9:
                                x, y, u = struct.unpack(">IIB", chunk)
                                dpi = (x * 0.0254, y * 0.0254) if u == 1 else None
                            if typ == b"IDAT":
                                idat += chunk
                            if typ == b"IEND":
                                ended = True
                                break
                            pos = end
                        if not width or not height or not ended or not idat:
                            raise ValueError("PNG 结构不完整")
                        dec = zlib.decompressobj()
                        total = 0
                        for offset in range(0, len(idat), 65536):
                            part = idat[offset : offset + 65536]
                            while part:
                                output = dec.decompress(
                                    part, min(65536, 256 * 1024 * 1024 - total + 1)
                                )
                                total += len(output)
                                part = dec.unconsumed_tail
                                if total > 256 * 1024 * 1024:
                                    raise ValueError("PNG 解压超过限制")
                        if not dec.eof or dec.unused_data:
                            raise ValueError("PNG 压缩流不完整或有多余数据")
                        if dpi is None:
                            add("dpi_unknown", rel, "缺少可核实物理 DPI")
                        elif a.min_dpi and min(dpi) + 0.1 < a.min_dpi:
                            add("low_dpi", rel, "物理 DPI 低于指定阈值")
                        coverage["images"].append(
                            {
                                "location": rel,
                                "width": width,
                                "height": height,
                                "dpi": dpi,
                            }
                        )
                    hashes.setdefault(hashlib.sha256(data).hexdigest(), []).append(rel)
                except (OSError, ValueError, struct.error, zlib.error):
                    add("damaged", rel, "文件损坏、不可读或超出检查限制")
        stems = {k[0] for k in files}
        for stem in sorted(stems):
            if (stem, ".png") not in files or (stem, ".pdf") not in files:
                add("missing_pair", stem, "缺少同目录同名 PNG 或 PDF")
            else:
                coverage["pairs"] += 1
        if a.report:
            with zipfile.ZipFile(a.report) as z:

                def safe_read(name, limit):
                    info = z.getinfo(name)
                    if info.file_size > limit:
                        raise ValueError("报告成员过大")
                    return z.read(info)

                rels = ET.fromstring(
                    safe_read("word/_rels/document.xml.rels", 4 * 1024 * 1024)
                )
                doc = ET.fromstring(safe_read("word/document.xml", 16 * 1024 * 1024))
                ids = [
                    v
                    for node in doc.iter()
                    for k, v in node.attrib.items()
                    if k.endswith(("}embed", "}link"))
                    or (node.tag.endswith("}imagedata") and k.endswith("}id"))
                ]
                used = set(ids)
                targets = {}
                for x in rels:
                    if (
                        x.get("Id") in used
                        and x.get("Type", "").endswith("/image")
                        and x.get("TargetMode") != "External"
                    ):
                        import posixpath

                        if x.get("Id") in targets:
                            raise ValueError("报告关系编号不唯一")
                        raw = x.get("Target", "")
                        if raw.startswith("/") or "\\" in raw:
                            raise ValueError("报告路径无效")
                        target = posixpath.normpath(posixpath.join("word", raw))
                        if not target.startswith("word/"):
                            raise ValueError("报告图片路径越界")
                        targets[x.get("Id")] = target
                if used - targets.keys():
                    raise ValueError("报告引用断链或外链")
                refs = [targets[rid] for rid in ids]
                coverage["report_references"] = len(refs)
                matched = set()
                fingerprints = {}
                for i, target in enumerate(refs, 1):
                    if target not in fingerprints:
                        fingerprints[target] = hashlib.sha256(
                            safe_read(target, 128 * 1024 * 1024)
                        ).hexdigest()
                    h = fingerprints[target]
                    if h in hashes:
                        if len(hashes[h]) > 1 or any(v in matched for v in hashes[h]):
                            add(
                                "duplicate_mapping",
                                f"报告图片 #{i}",
                                "重复源图或多次引用，需人工核查",
                            )
                        matched.update(hashes[h])
                    else:
                        coverage["report_extras"] += 1
                        add(
                            "report_extra",
                            f"报告图片 #{i}",
                            "未找到完全匹配的源图，请核对压缩、装饰图或过期图",
                        )
                for (stem, ext), paths in files.items():
                    if (
                        ext == ".png"
                        and paths[0].relative_to(root).as_posix() not in matched
                    ):
                        add(
                            "report_unmatched",
                            paths[0].relative_to(root).as_posix(),
                            "未精确匹配报告引用；压缩或格式差异需人工核对",
                        )
        if not stems:
            add("no_evidence", ".", "未发现可检查图件")
    except (SystemExit, Exception):
        add("invalid_input", ".", "输入无效或报告无法读取")
    codes = {x["code"] for x in findings}
    status = (
        "block"
        if codes & {"damaged", "missing_pair", "low_dpi", "symlink"}
        else "unknown"
        if codes & {"no_evidence", "invalid_input"}
        else "review"
        if codes
        & {"dpi_unknown", "duplicate_mapping", "report_unmatched", "report_extra"}
        else "clear"
    )
    print(
        json.dumps(
            dict(status=status, findings=findings, coverage=coverage),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
