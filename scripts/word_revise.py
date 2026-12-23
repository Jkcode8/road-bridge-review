#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Word 修订模式（track changes）：只改无歧义文字错误，生成带 w:ins/w:del 的副本。

用法:
  python3 word_revise.py --docx 说明.docx --revisions revisions.json --out 报告修订版.docx
revisions.json 格式（见 templates/revisions.example.json）:
  [{"find":"桥粱","replace":"桥梁","reason":"错别字"},
   {"find":"CJJ 11-2011","replace":"CJJ 11-2011（2019年版）","occurrence":1}]
occurrence 可选：改第几次出现（默认1）；"all": true 改全部出现。
锚点找不到直接报错退出，绝不静默跳过。原文件只读。
红线：修订只用于错别字、标点、规范名称/年版补全等无歧义文字错误；
设计数字、参数、结论一律不改——那类问题用 word_comment.py 批注。
"""
import argparse, copy, datetime, json, sys, zipfile
from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
def q(t): return f"{{{W}}}{t}"
AUTHOR = "校审"
DATE = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%dT%H:%M:%S+08:00")
rev_id = [1000]

def para_text(p):
    return "".join(t.text or "" for r in p.findall(q("r")) for t in r.findall(q("t")))

def split_runs(para, s, e):
    runs, pos = [], 0
    for r in para.findall(q("r")):
        ts = r.findall(q("t"))
        if not ts: continue
        txt = "".join(t.text or "" for t in ts)
        runs.append((r, pos, pos + len(txt), txt)); pos += len(txt)
    inside = []
    for r, a, b, txt in runs:
        if b <= s or a >= e: continue
        if a >= s and b <= e:
            inside.append(r); continue
        bounds = sorted({a, b, max(a, s), min(b, e)})
        pieces = []
        for x, y in zip(bounds, bounds[1:]):
            if x == y: continue
            nr = copy.deepcopy(r)
            for child in list(nr):
                if child.tag != q("rPr"): nr.remove(child)
            t = etree.SubElement(nr, q("t")); seg = txt[x-a:y-a]; t.text = seg
            if seg[:1].isspace() or seg[-1:].isspace():
                t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            pieces.append((nr, x, y))
        parent = r.getparent(); idx = list(parent).index(r); parent.remove(r)
        for i, (nr, x, y) in enumerate(pieces):
            parent.insert(idx + i, nr)
            if x >= s and y <= e: inside.append(nr)
    if not inside: raise SystemExit(f"空区间 {s}-{e}: {para_text(para)[:60]!r}")
    return inside

def make_run_like(tpl, text, del_text=False):
    nr = etree.Element(q("r"))
    rpr = tpl.find(q("rPr"))
    if rpr is not None: nr.append(copy.deepcopy(rpr))
    t = etree.SubElement(nr, q("delText") if del_text else q("t")); t.text = text
    if text[:1].isspace() or text[-1:].isspace():
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return nr

def revise_once(doc, find, replace):
    """改文档中 find 的下一次出现（跳过已修订区），返回是否改到。"""
    for p in doc.findall(f".//{q('p')}"):
        txt = para_text(p); i = txt.find(find)
        if i < 0: continue
        runs = split_runs(p, i, i + len(find))
        parent = runs[0].getparent(); idx = list(parent).index(runs[0])
        dele = etree.Element(q("del"))
        dele.set(q("id"), str(rev_id[0])); rev_id[0] += 1
        dele.set(q("author"), AUTHOR); dele.set(q("date"), DATE)
        for r in runs:
            dele.append(make_run_like(r, "".join(t.text or "" for t in r.findall(q("t"))), del_text=True))
        ins = etree.Element(q("ins"))
        ins.set(q("id"), str(rev_id[0])); rev_id[0] += 1
        ins.set(q("author"), AUTHOR); ins.set(q("date"), DATE)
        if replace: ins.append(make_run_like(runs[0], replace))
        for r in runs: parent.remove(r)
        parent.insert(idx, ins); parent.insert(idx, dele)
        return True
    return False

def main():
    ap = argparse.ArgumentParser(description="Word 修订模式：无歧义文字错误以 track changes 改在副本上")
    ap.add_argument("--docx", required=True, help="原说明 docx（只读）")
    ap.add_argument("--revisions", required=True, help="revisions.json（格式见 templates/revisions.example.json）")
    ap.add_argument("--out", required=True, help="输出修订版 docx")
    a = ap.parse_args()
    revs = json.load(open(a.revisions, encoding="utf-8"))
    if isinstance(revs, dict): revs = revs.get("revisions", [])
    zin = zipfile.ZipFile(a.docx)
    parts = {n: zin.read(n) for n in zin.namelist()}; order = zin.namelist()
    doc = etree.fromstring(parts["word/document.xml"])
    done = 0
    for rv in revs:
        find, replace = rv["find"], rv.get("replace", "")
        times = 999 if rv.get("all") else int(rv.get("occurrence", 1))
        # occurrence=N 表示只改第 N 次：先数总出现，逐次改会改变文本，故 occurrence>1 时要求锚点带上下文唯一化
        if times == 999:
            n = 0
            while revise_once(doc, find, replace): n += 1
            if n == 0: sys.exit(f"锚点找不到，未做任何输出: {find!r}")
            print(f"修订 x{n}: {find!r} -> {replace!r} {rv.get('reason','')}")
            done += n
        else:
            if times > 1:
                sys.exit(f"occurrence={times} 不支持逐次定位，请把 find 写成带上下文的唯一锚点: {find!r}")
            if not revise_once(doc, find, replace):
                sys.exit(f"锚点找不到，未做任何输出: {find!r}")
            print(f"修订: {find!r} -> {replace!r} {rv.get('reason','')}")
            done += 1
    parts["word/document.xml"] = etree.tostring(doc, xml_declaration=True, encoding="UTF-8", standalone=True)
    if "word/settings.xml" in parts:
        settings = etree.fromstring(parts["word/settings.xml"])
        if settings.find(q("trackRevisions")) is None:
            settings.insert(0, etree.Element(q("trackRevisions")))
            parts["word/settings.xml"] = etree.tostring(settings, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
        for n in order: z.writestr(n, parts[n])
    print(f"完成 {done} 处修订 -> {a.out}（Word 打开即显示修订，可逐条接受/拒绝）")

if __name__ == "__main__":
    main()
