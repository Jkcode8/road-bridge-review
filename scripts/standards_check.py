#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""引用规范抽取：列出文件中全部规范引用，供联网核查现行版本。

用法:
  python3 standards_check.py --text 说明.txt --out standards.json
本脚本只抽取、不判定版本状态——判定必须联网查权威来源（见 references/checklist.md 第六节），
禁止凭记忆断言废止/现行。可用 --known known.json 传入已核实结论合并输出：
  {"JTG/T D32-2012": {"status":"已废止","current":"JTG/T 3332-2026","source":"交通运输部公告…"}}
"""
import argparse, json, re
from collections import Counter

PAT = re.compile(
    r"(?<![A-Z])(GB/T|GB|JTG/T|JTG|JT/T|JTJ|CJJ/T|CJJ|SL/T|SL|DB\d{2}/T|JGJ|CECS)"
    r"\s*([A-Z]?[0-9]+(?:\.[0-9]+)?(?:-[0-9]+)?)\s*[-—–]\s*(\d{4})"
    r"(?:\s*[（(](\d{4})年版[）)])?"
    r"\s*《?([^\n，。；;]{2,40}?规范|导则|标准|规程)?》?")


def main():
    ap = argparse.ArgumentParser(description="抽取规范引用清单供联网核查")
    ap.add_argument("--text", nargs="+", required=True, help="extract.py 产出的文本")
    ap.add_argument("--known", default=None, help="已核实结论 JSON（编号->status/current/source）")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    known = json.load(open(a.known, encoding="utf-8")) if a.known else {}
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
        k = known.get(code, {})
        rows.append({"code": code, "name_in_file": names.get(code, ""), "mentions": n,
                     "status": k.get("status", "待联网核查"),
                     "current": k.get("current", ""), "source": k.get("source", "")})
        print(code, names.get(code, ""), f"x{n}", "->", rows[-1]["status"],
              rows[-1]["current"])
    print(f"共 {len(rows)} 项引用；状态判定须联网核查，未核实不得断言。")
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("written:", a.out)


if __name__ == "__main__":
    main()
