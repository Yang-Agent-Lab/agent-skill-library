import argparse
import json
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
W15 = "{http://schemas.microsoft.com/office/word/2012/wordml}"
findings = []


def add(code, location, detail):
    findings.append(dict(code=code, location=location, detail=detail))


def read(path):
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        names = [x.filename for x in infos]
        if (
            len(names) != len(set(names))
            or len(names) > 10000
            or sum(x.file_size for x in infos) > 200_000_000
        ):
            raise ValueError("unsafe archive")
        if "word/document.xml" not in names:
            raise ValueError("missing document")
        parts = {}
        for n in names:
            if (
                n.startswith("word/")
                and n.endswith(".xml")
                and (
                    n == "word/document.xml"
                    or n.startswith("word/comments")
                    or n.startswith("word/header")
                    or n.startswith("word/footer")
                    or n in ("word/footnotes.xml", "word/endnotes.xml")
                )
            ):
                if z.getinfo(n).file_size > 32000000:
                    raise ValueError("xml too large")
                raw = z.read(n)
                if b"<!DOCTYPE" in raw.upper():
                    raise ValueError("unsafe xml")
                parts[n] = ET.fromstring(raw)
        if parts["word/document.xml"].tag != W + "document":
            raise ValueError("unexpected document root")
        unknown = any(
            n.startswith("word/comments")
            and n
            not in (
                "word/comments.xml",
                "word/commentsExtended.xml",
                "word/commentsIds.xml",
                "word/commentsExtensible.xml",
            )
            for n in names
        )
        comments = parts.get("word/comments.xml")
        ext = parts.get("word/commentsExtended.xml")
        if comments is not None and (
            comments.tag != W + "comments"
            or any(c.tag != W + "comment" for c in comments)
        ):
            unknown = True
        if ext is not None and (
            ext.tag != W15 + "commentsEx"
            or any(c.tag != W15 + "commentEx" for c in ext)
        ):
            unknown = True
        cs = []
        if comments is not None:
            for c in comments.findall(W + "comment"):
                ids = [
                    p.get(W14 + "paraId")
                    for p in c.findall(".//" + W + "p")
                    if p.get(W14 + "paraId")
                ]
                body = "".join(t.text or "" for t in c.iter(W + "t"))
                cs.append((ids, body, c.get(W + "id")))
        entries = [] if ext is None else list(ext.findall(W15 + "commentEx"))
        ex = {e.get(W15 + "paraId"): e for e in entries}
        allids = [i for ids, _, _ in cs for i in ids]
        commentids = [i for _, _, i in cs if i is not None]
        exids = [e.get(W15 + "paraId") for e in entries]
        if (
            len(allids) != len(set(allids))
            or len(commentids) != len(set(commentids))
            or len(exids) != len(set(exids))
            or None in exids
        ):
            unknown = True
        revisions = sum(
            1
            for n, root in parts.items()
            if not n.startswith("word/comments")
            for e in root.iter()
            if e.tag
            in {
                W + x
                for x in (
                    "ins",
                    "del",
                    "moveFrom",
                    "moveTo",
                    "rPrChange",
                    "pPrChange",
                    "tblPrChange",
                    "trPrChange",
                    "tcPrChange",
                    "sectPrChange",
                    "numberingChange",
                )
            }
        )
        if not cs and (
            ex
            or any(
                e.tag in (W + "commentReference", W + "commentRangeStart")
                for e in parts["word/document.xml"].iter()
            )
        ):
            unknown = True
        return cs, ex, revisions, unknown


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(
            json.dumps(
                {
                    "status": "unknown",
                    "findings": [
                        {
                            "code": "INVALID_ARGUMENTS",
                            "location": "input",
                            "detail": "Invalid arguments",
                        }
                    ],
                    "coverage": {},
                }
            )
        )
        self.exit(2)


p = Parser()
p.add_argument("current")
p.add_argument("--stage", required=True, choices=["revision", "final"])
p.add_argument("--original")
a = p.parse_args()
coverage = {
    "stage": a.stage,
    "original_compared": False,
    "comments": None,
    "revisions": None,
    "thread_format": "unknown",
    "original_comments": None,
    "matched_original_comments": 0,
    "nonempty_replies": 0,
}
try:
    cs, ex, rev, unfamiliar = read(a.current)
    coverage.update(comments=len(cs), revisions=rev)
    if unfamiliar:
        add(
            "UNRECOGNIZED_COMMENT_FORMAT",
            "comments",
            "Unknown format or duplicate identifier; inspect manually",
        )
    if a.stage == "final":
        if cs:
            add("FINAL_COMMENTS", "comments", "Comments remain")
        if rev:
            add("FINAL_REVISIONS", "document", "Tracked changes remain")
    else:
        id_to_comment = {i: (ids, body, cid) for ids, body, cid in cs for i in ids}
        parents = {key: e.get(W15 + "paraIdParent") for key, e in ex.items()}
        valid_threads = (
            bool(ex)
            and not unfamiliar
            and all(ids and any(i in ex for i in ids) for ids, _, _ in cs)
        )
        if cs and not valid_threads:
            add("THREAD_UNKNOWN", "comments", "Thread metadata incomplete")
        if valid_threads:
            coverage["thread_format"] = "commentsExtended"
            for key, parent in parents.items():
                if key not in id_to_comment or (parent and parent not in id_to_comment):
                    add("THREAD_UNKNOWN", "comments", "Orphan thread entry")
                    valid_threads = False
                seen = set()
                node = key
                while node and node in parents:
                    if node in seen:
                        add("THREAD_UNKNOWN", "comments", "Cyclic thread")
                        valid_threads = False
                        break
                    seen.add(node)
                    node = parents[node]
            if any(e.get(W15 + "done") in ("1", "true") for e in ex.values()):
                add("RESOLVED_COMMENT", "comments", "A comment is marked resolved")
        if a.original:
            old, oldex, _, old_unknown = read(a.original)
            coverage["original_compared"] = True
            old_replies = [
                c
                for c in old
                if any(i in oldex and oldex[i].get(W15 + "paraIdParent") for i in c[0])
            ]
            old = [c for c in old if c not in old_replies]
            coverage["original_comments"] = len(old)
            if old_replies:
                add(
                    "PRIOR_REPLIES",
                    "original comments",
                    "Check that previous replies remain attached to their threads",
                )
            if old and not cs and not unfamiliar:
                add(
                    "ORIGINAL_COMMENT_MISSING",
                    "comments",
                    "Original comments exist but the revision contains none",
                )
            if old_unknown:
                add(
                    "UNRECOGNIZED_COMMENT_FORMAT",
                    "original comments",
                    "Unknown format or duplicate identifier",
                )
            if not old:
                add(
                    "NO_ORIGINAL_COMMENTS",
                    "original comments",
                    "No original comments to verify",
                )
            # Only root comments can preserve originals; a reply cannot substitute for one.
            roots = [
                (ids, body, cid)
                for ids, body, cid in cs
                if valid_threads and any(i in ex and not parents.get(i) for i in ids)
            ]
            used = set()
            old_counts = Counter(body for _, body, _ in old)
            current_counts = Counter(body for _, body, _ in roots)
            for ids, body, _ in old:
                exact = [
                    j
                    for j, (curids, text, _) in enumerate(roots)
                    if j not in used and body == text and set(ids) & set(curids)
                ]
                if len(exact) == 1:
                    used.add(exact[0])
                    coverage["matched_original_comments"] += 1
                    continue
                same = [
                    j
                    for j, (_, text, _) in enumerate(roots)
                    if j not in used and text == body
                ]
                if not cs and not unfamiliar:
                    continue
                if valid_threads and not same:
                    add(
                        "ORIGINAL_COMMENT_MISSING",
                        "comments",
                        "An original comment could not be matched",
                    )
                elif (
                    len(same) == 1
                    and old_counts[body] == 1
                    and current_counts[body] == 1
                ):
                    used.add(same[0])
                    coverage["matched_original_comments"] += 1
                    add(
                        "MATCH_WITHOUT_STABLE_ID",
                        "comments",
                        "Original text matched without stable marker; inspect manually",
                    )
                else:
                    add(
                        "ORIGINAL_MATCH_UNKNOWN",
                        "comments",
                        "Original comment match is ambiguous",
                    )
            if valid_threads:
                if len(roots) > len(used):
                    add(
                        "UNMATCHED_THREAD",
                        "comments",
                        "Additional or unmatched root comments require review",
                    )
                for j in used:
                    ids, _, _ = roots[j]
                    children = [key for key, parent in parents.items() if parent in ids]
                    nonempty = [
                        key
                        for key in children
                        if key in id_to_comment and id_to_comment[key][1].strip()
                    ]
                    coverage["nonempty_replies"] += len(nonempty)
                    if not nonempty:
                        add(
                            "REPLY_MISSING",
                            "comments",
                            "An original comment has no nonempty linked reply",
                        )
        else:
            add("ORIGINAL_NOT_PROVIDED", "comments", "Preservation cannot be verified")
        if not rev:
            add(
                "NO_TRACKED_CHANGES",
                "document",
                "No tracked changes detected; inspect manually",
            )
    blocks = {
        "FINAL_COMMENTS",
        "FINAL_REVISIONS",
        "ORIGINAL_COMMENT_MISSING",
        "REPLY_MISSING",
        "RESOLVED_COMMENT",
    }
    status = (
        "block"
        if any(f["code"] in blocks for f in findings)
        else ("review" if findings else "clear")
    )
except Exception:
    status = "unknown"
    add("INVALID_INPUT", "input", "Input cannot be safely inspected")
print(
    json.dumps(
        dict(status=status, findings=findings, coverage=coverage), ensure_ascii=False
    )
)
