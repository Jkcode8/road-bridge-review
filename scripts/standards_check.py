#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""引用规范核查：抽取全部引用，先查本地规范库判定，库中无/版本对不上再联网。

用法:
  python3 standards_check.py --text 说明.txt 图纸.txt --out standards.json
本地库 references/standards-db.json 只存编号/名称/现行年份/状态/核查日期/来源，
不存原文。判定分四类:
  现行（本地库）      引用年份=库中现行年份
  已废止/被代替（本地库） 引用的是废止版，代替编号见 replaced_by
  版本不符（本地库）  同编号但年份与现行年份不同（旧版或写错，须联网确认）
  需联网核实          库中无此编号，禁止凭记忆断言，逐项联网查
本地库判定仍建议抽查来源链接；库的核查日期见 standards-db.json。
可用 --known known.json 传入联网核实结论覆盖本地判定。
"""
import argparse, json, os, re
from collections import Counter

PAT = re.compile(
    r"(?<![A-Z])(GB/T|GB|JTG/T|JTG|JT/T|JTJ|CJJ/T|CJJ|SL/T|SL|DB\d{2}/T|JGJ|CECS)"
    r"\s*([A-Z]?[0-9]+(?:\.[0-9]+)?(?:-[0-9]+)?)\s*[-—–]\s*(\d{4})"
    r"(?:\s*[（(](\d{4})年版[）)])?"
    r"\s*《?([^\n，。；;]{2,40}?规范|导则|标准|规程)?》?")
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references", "standards-db.json")

def load_db(path=DB_PATH):
    if not os.path.exists(path): return {}
    db = json.load(open(path, encoding="utf-8"))
    out = {}
    for e in db.get("standards", []):
        # code 形如 "JTG B01-2014"；索引键去掉年份
        m = re.match(r"^(.*?)-(\d{4})$", e["code"].strip())
        key = m.group(1) if m else e["code"].strip()
        out[key] = e
    return out

def judge(code, db):
    m = re.match(r"^(.*?)-(\d{4})", code)
    if not m: return "需联网核实", "", ""
    key, year = m.group(1), int(m.group(2))
    e = db.get(key)
    if not e: return "需联网核实", "", ""
    cur = e.get("current_year")
    if cur and year == cur and e.get("status") not in ("已废止",):
        return "现行（本地库）", e["code"], e.get("source", "")
    if e.get("status") in ("已废止", "被代替"):
        return f"{e['status']}（本地库）", e.get("replaced_by", ""), e.get("source", "")
    if cur and year == cur:
        return "现行（本地库）", e["code"], e.get("source", "")
    if cur and year != cur:
        return "版本不符（本地库，须联网确认）", e["code"], e.get("source", "")
    return "需联网核实", "", e.get("source", "")

def main():
    ap = argparse.ArgumentParser(description="抽取规范引用并查本地规范库判定")
    ap.add_argument("--text", nargs="+", required=True, help="extract.py 产出的文本")
    ap.add_argument("--known", default=None, help="联网核实结论 JSON（编号->status/current/source），覆盖本地判定")
    ap.add_argument("--db", default=DB_PATH, help="规范库路径（默认 references/standards-db.json）")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    known = json.load(open(a.known, encoding="utf-8")) if a.known else {}
    db = load_db(a.db)
    found = Counter(); names = {}
    for path in a.text:
        text = open(path, encoding="utf-8", errors="ignore").read()
        for m in PAT.finditer(text):
            code = f"{m.group(1)} {m.group(2)}-{m.group(3)}"
            if m.group(4): code += f"（{m.group(4)}年版）"
            found[code] += 1
            if m.group(5): names.setdefault(code, m.group(5).strip())
    rows = []
    for code, n in sorted(found.items()):
        status, current, source = judge(code, db)
        k = known.get(code)
        if k:
            status, current, source = k.get("status", status), k.get("current", current), k.get("source", source)
        rows.append({"code": code, "name_in_file": names.get(code, ""), "mentions": n,
                     "status": status, "current": current, "source": source})
        print(code, names.get(code, ""), f"x{n}", "->", status, current)
    need = sum(1 for r in rows if r["status"] == "需联网核实")
    print(f"共 {len(rows)} 项引用；本地库判定 {len(rows)-need} 项，需联网核实 {need} 项（未核实不得断言）。")
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("written:", a.out)

if __name__ == "__main__":
    main()
