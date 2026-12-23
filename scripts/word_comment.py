#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""报告批注版 Word：在说明原文锚点处加批注（不改设计数字）。

用法:
  python3 word_comment.py --docx 说明.docx --comments comments.json --out 报告批注版.docx
comments.json 格式见 templates/comments.example.json：
  [{"anchor":"总长62m","code":"M-02","text":"与图纸55.6m矛盾……","nth":1}]
anchor 为原文中可定位的短语；nth 为第几次出现。找不到锚点会报错列出，不静默跳过。
依赖: lxml。原文件不改动。
"""
import argparse, copy, json, os, zipfile
from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
def q(t): return f"{{{W}}}{t}"


def para_text(p):
    return "".join(t.text or "" for r in p.findall(q("r")) for t in r.findall(q("t")))


def main():
    ap = argparse.ArgumentParser(description="给说明 docx 加校审批注")
    ap.add_argument("--docx", required=True)
    ap.add_argument("--comments", required=True, help="comments.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--author", default="校审")
    ap.add_argument("--date", default="2026-12-23T00:00:00+08:00", help="批注日期 ISO 格式")
    a = ap.parse_args()
    items = json.load(open(a.comments, encoding="utf-8"))
    zin = zipfile.ZipFile(a.docx)
    parts = {n: zin.read(n) for n in zin.namelist()}; order = zin.namelist()
    doc = etree.fromstring(parts["word/document.xml"])
    paras = doc.findall(f".//{q('p')}")
    comments, missing = [], []
    for idx, it in enumerate(items):
        hits = [p for p in paras if it["anchor"] in para_text(p)]
        nth = it.get("nth", 1)
        if len(hits) < nth:
            missing.append(it["anchor"]); continue
        p = hits[nth-1]
        # 在段首插入 commentRangeStart，段尾插入 End + reference
        start = etree.Element(q("commentRangeStart")); start.set(q("id"), str(idx))
        end = etree.Element(q("commentRangeEnd")); end.set(q("id"), str(idx))
        run = etree.SubElement(p, q("r"))
        ref = etree.SubElement(run, q("commentReference")); ref.set(q("id"), str(idx))
        p.insert(0, start); p.insert(len(p)-1, end)
        comments.append((idx, f"【{it['code']}】{it['text']}"))
    if missing:
        raise SystemExit(f"锚点未找到（未生成文件）: {missing}")
    # comments part
    root = etree.Element(q("comments"), nsmap={"w": W})
    for idx, text in comments:
        c = etree.SubElement(root, q("comment"))
        c.set(q("id"), str(idx)); c.set(q("author"), a.author); c.set(q("date"), a.date)
        p = etree.SubElement(c, q("p")); r = etree.SubElement(p, q("r"))
        t = etree.SubElement(r, q("t")); t.text = text
    parts["word/comments.xml"] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    if "word/comments.xml" not in order: order.append("word/comments.xml")
    # content types + rels
    ct = etree.fromstring(parts["[Content_Types].xml"])
    if not any(e.get("PartName") == "/word/comments.xml" for e in ct):
        ov = etree.SubElement(ct, "Override")
        ov.set("PartName", "/word/comments.xml")
        ov.set("ContentType", "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml")
    parts["[Content_Types].xml"] = etree.tostring(ct, xml_declaration=True, encoding="UTF-8", standalone=True)
    rels_name = "word/_rels/document.xml.rels"
    rels = etree.fromstring(parts[rels_name])
    if not any(e.get("Target") == "comments.xml" for e in rels):
        rid = f"rId{max([int(e.get('Id')[3:]) for e in rels if e.get('Id','').startswith('rId')] + [0]) + 1}"
        rel = etree.SubElement(rels, "Relationship")
        rel.set("Id", rid); rel.set("Type", f"{R}/comments"); rel.set("Target", "comments.xml")
    parts[rels_name] = etree.tostring(rels, xml_declaration=True, encoding="UTF-8", standalone=True)
    parts["word/document.xml"] = etree.tostring(doc, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        for n in order: z.writestr(n, parts[n])
    print(f"written: {a.out}  批注 {len(comments)} 条")


if __name__ == "__main__":
    main()
