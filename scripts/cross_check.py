#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三方对照线索抽取：从说明/图纸/工程量表文本中抽关键参数候选值并标出不一致。

用法:
  python3 cross_check.py --text 说明.txt 图纸.txt --out cross.json

输出只是线索：每个参数在各文件中的出现值与上下文，结论须回原页核对。
"""
import argparse, json, re
from collections import defaultdict

# 参数名 -> 正则（捕获数值组）
PARAMS = {
    "桥长/全长(m)": r"(?:全长|总长|桥长)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(?:m|米|cm|厘米)",
    "跨径": r"(\d+)\s*[×xX]\s*(\d+(?:\.\d+)?)\s*m",
    "桥宽(m)": r"桥宽(?:为)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*m",
    "伸缩缝型号": r"(D\s?\d{2,3})\s*型?伸缩|(\d{2,3})\s*型伸缩",
    "桥面高程(m)": r"(?:桥面高程|设计高程)\s*[:：]?\s*(\d+\.\d+)\s*m?",
    "洪水位(m)": r"(?:洪水位|P\s*=\s*1%\s*水位)\s*[:：]?\s*(\d+\.\d+)\s*m?",
    "通航净高/净宽(m)": r"净[高宽]\s*[:：]?\s*(\d+(?:\.\d+)?)\s*m",
    "桩径": r"[φΦ]\s?(\d+(?:\.\d+)?)\s*(?:m|米|cm)?\s*(?:钻孔)?(?:灌注)?桩",
    "荷载等级": r"(城[—\-–]?[AB]级|公路[—\-–]?[ⅠⅡI]+级)",
    "地震动峰值加速度": r"(\d+\.\d+)\s*g\b",
    "混凝土等级": r"\b(C\s?\d{2})\b",
    "纵坡": r"纵坡\s*[:：]?\s*(-?\d+(?:\.\d+)?)\s*%",
    "图号": r"([A-Z]{2,}-[A-Z0-9]+-\d{1,2})\b",
    "占位文字": r"(起点地名|终点地名|某某|XXX|待定)",
    "模板残留": r"(e\s*=\s*cos|吊杆|边跨半跨)",
}


def scan(path):
    text = open(path, encoding="utf-8", errors="ignore").read()
    # 页码标记定位
    marks = [(m.start(), m.group(1)) for m in re.finditer(r"PDF第(\d+)页", text)]
    def page_of(pos):
        pg = None
        for s, p in marks:
            if s <= pos: pg = p
            else: break
        return pg
    found = defaultdict(list)
    for name, pat in PARAMS.items():
        for m in re.finditer(pat, text):
            val = "×".join(g for g in m.groups() if g)
            ctx = text[max(0, m.start()-30):m.end()+30].replace("\n", " ")
            found[name].append({"value": val, "page": page_of(m.start()), "context": ctx})
    return found


def main():
    ap = argparse.ArgumentParser(description="抽取关键参数候选值，标出跨文件不一致")
    ap.add_argument("--text", nargs="+", required=True, help="extract.py 产出的文本文件（说明/图纸/工程量表）")
    ap.add_argument("--out", default=None, help="输出 JSON 路径")
    a = ap.parse_args()
    per_file = {p: scan(p) for p in a.text}
    report = {}
    for name in PARAMS:
        vals = {}
        for p, found in per_file.items():
            vs = sorted({h["value"] for h in found.get(name, [])})
            if vs: vals[p] = vs
        allv = sorted({v for vs in vals.values() for v in vs})
        report[name] = {"distinct_values": allv, "by_file": vals,
                        "hits": {p: f.get(name, []) for p, f in per_file.items()}}
        flag = "  <-- 多值，须三方核对" if len(allv) > 1 else ""
        print(f"{name}: {allv}{flag}")
    if a.out:
        json.dump(report, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("written:", a.out)


if __name__ == "__main__":
    main()
