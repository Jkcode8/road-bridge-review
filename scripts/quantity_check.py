#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工程量量级校验：面积≈长×宽、体积≈面积×厚度、分项和、数量推算、雷同/系数嫌疑。

用法:
  python3 quantity_check.py --input quantities.json --out qty.json
输入格式见 templates/quantities.example.json。输出逐项 PASS/FLAG 与偏差比。
"""
import argparse, json


def check(item):
    kind = item["kind"]; tol = item.get("tolerance", 0.05)
    if kind == "area":      # stated vs length*width
        expect = item["length"] * item["width"]
    elif kind == "volume":  # stated vs area*thickness
        expect = item["area"] * item["thickness"]
    elif kind == "sum":     # stated total vs sum of parts
        expect = sum(item["parts"])
    elif kind == "count":   # stated vs units*per_unit (支座=梁片×支承线等)
        expect = item["units"] * item["per_unit"]
    elif kind == "ratio":   # stated vs base*factor，查统一系数嫌疑
        expect = item["base"] * item["factor"]
    else:
        return {**item, "status": "SKIP", "note": f"未知 kind {kind}"}
    stated = item["stated"]
    ratio = stated / expect if expect else float("inf")
    ok = abs(ratio - 1) <= tol
    return {**item, "expected": round(expect, 3), "ratio": round(ratio, 3),
            "status": "PASS" if ok else "FLAG",
            "note": item.get("note", "") if ok else
                    f"表计 {stated} vs 推算 {expect:.3g}，比值 {ratio:.2f}，须核计量范围/构成"}


def main():
    ap = argparse.ArgumentParser(description="工程量量级校验")
    ap.add_argument("--input", required=True, help="quantities.json，格式见 templates/quantities.example.json")
    ap.add_argument("--out", default=None, help="输出 JSON 路径")
    a = ap.parse_args()
    data = json.load(open(a.input, encoding="utf-8"))
    results = [check(it) for it in data["items"]]
    # 雷同嫌疑：不同桥同名同值
    seen = {}
    for it in data["items"]:
        key = (it.get("name"), it.get("stated"))
        if it.get("bridge") and key in seen and seen[key] != it["bridge"]:
            results.append({"name": it.get("name"), "status": "FLAG",
                            "note": f"{seen[key]} 与 {it['bridge']} 数值完全相同 ({it.get('stated')})，疑套用，须核计算范围"})
        elif it.get("bridge"):
            seen[key] = it["bridge"]
    for r in results:
        print(r["status"], r.get("bridge", ""), r.get("name", ""), "-", r.get("note", ""))
    if a.out:
        json.dump(results, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("written:", a.out)


if __name__ == "__main__":
    main()
