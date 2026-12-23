#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""计算结果量级复核：支座反力/桩长桩径/配筋率/弯矩/挠跨比/裂缝/钢束用量等经验量级校验。

用法:
  python3 scripts/calc_check.py --input calc.json
  python3 scripts/calc_check.py --input calc.json --out calc-check.json

输入 calc.json 格式见 templates/calc.example.json：
  {"project": "工程名",
   "items": [
     {"site": "甲桥", "name": "单支座最大反力", "type": "bearing_reaction",
      "value": 1250, "unit": "kN",
      "context": {"structure_type": "预应力混凝土空心板", "span_m": 13}}]}

type 取值（中文别名亦可，如「支座反力」「桩长」「配筋率」）:
  bearing_reaction        单支座反力 kN        （须 context.span_m 跨径）
  pile_length             桩长 m               （建议 context.geology 地质/持力层）
  pile_diameter           桩径 m（unit=mm 自动换算）
  reinforcement_ratio     配筋率 %             （建议 context.component 构件类别）
  bending_moment          弯矩 kN·m（单梁/单板）（须 context.span_m）
  deflection_span_ratio   挠度/跨径比，可填 "1/800"、"L/800"、0.00125 或 800
  crack_width             最大裂缝宽度 mm
  prestress_steel_per_m3  预应力钢束用量 kg/m³（每方混凝土）
  rebar_per_m3            普通钢筋用量 kg/m³（每方混凝土）
  girder_depth            梁高 m               （须 context.span_m，按高跨比判）

重要声明:
  本脚本只做量级复核，不代替结构计算。脚本内全部区间为常见公路桥梁的
  经验量级（用于发现小数点/单位/口径类明显错误），不是规范限值，
  不得引作设计或审查依据；判 PASS 只表示量级未见明显异常，
  判 FLAG（异常/偏大/偏小/缺上下文无法判）一律须人工结合计算书、
  地质与构件类别确认后再定性。
"""
import argparse, json, os, re, sys

# ---------------------------------------------------------------- 经验量级表
# 下列区间均为经验量级（非规范限值）：常规跨径公路梁桥的常见取值带，
# 放宽到足以容纳结构形式/荷载等级差异，只拦截数量级、单位、小数点类错误。
# (下限, 上限, 说明)；按跨径分档的用 span_bands。
RULES = {
    "bearing_reaction": {
        "cn": "单支座反力", "unit": "kN", "need": ["span_m"],
        "span_bands": [  # (跨径上限m, 反力下限kN, 反力上限kN)
            (13, 100, 2000), (25, 300, 4000), (40, 600, 8000), (1e9, 1000, 20000)],
        "hint": "远超经验带多为全桥/整联总反力误填为单支座，或 t 与 kN 混淆",
    },
    "pile_length": {
        "cn": "桩长", "unit": "m", "need": [], "range": (10, 80),
        "hint": "桩长取决于持力层埋深，无地质上下文时只能判量级、不能判合理性",
    },
    "pile_diameter": {
        "cn": "桩径", "unit": "m", "need": [], "range": (0.8, 2.5),
        "hint": "常规钻孔灌注桩桩径多在 1.0~2.0m；填 1200 多为 mm 未换算",
    },
    "reinforcement_ratio": {
        "cn": "配筋率", "unit": "%", "need": [], "range": (0.2, 3.5),
        "by_component": {  # 构件类别关键词 -> (下限, 上限)
            "桩": (0.2, 1.2), "墩": (0.4, 3.0), "柱": (0.4, 3.0),
            "盖梁": (0.4, 2.5), "承台": (0.1, 1.0), "板": (0.3, 2.5), "梁": (0.5, 3.0)},
        "hint": "主梁纵向配筋率常见 0.5%~2.5%；>4% 多为口径（全截面/有效截面）或小数点错误",
    },
    "bending_moment": {
        "cn": "弯矩（单梁/单板）", "unit": "kN·m", "need": ["span_m"],
        "span_bands": [  # (跨径上限m, 弯矩下限, 上限) 单梁/单板跨中量级
            (13, 200, 3000), (20, 800, 8000), (30, 2500, 20000),
            (40, 5000, 40000), (1e9, 10000, 120000)],
        "hint": "须确认是单梁/单板还是全截面、标准组合还是基本组合，口径不同量级差数倍",
    },
    "deflection_span_ratio": {
        "cn": "挠度/跨径比", "unit": "1/n", "need": [],
        "range": (400, 2500),  # 以分母 n 计：1/2500 ~ 1/400
        "hint": "使用阶段挠跨比常见 1/1500~1/600；分母 <400 挠度偏大，>2500 疑只计了部分荷载",
    },
    "crack_width": {
        "cn": "最大裂缝宽度", "unit": "mm", "need": [], "range": (0.03, 0.30),
        "hint": "计算裂缝宽度常见 0.05~0.25mm；>0.35mm 须核构件类别/环境/组合，>1 疑单位错误",
    },
    "prestress_steel_per_m3": {
        "cn": "预应力钢束用量", "unit": "kg/m³", "need": [], "range": (10, 70),
        "hint": "预应力梁每方混凝土钢绞线常见 20~50kg；远超多为把普通钢筋一并计入或分母口径错误",
    },
    "rebar_per_m3": {
        "cn": "普通钢筋用量", "unit": "kg/m³", "need": [], "range": (40, 260),
        "hint": "梁体每方混凝土普通钢筋常见 90~200kg，桩基偏低、盖梁/节点偏高",
    },
    "girder_depth": {
        "cn": "梁高（高跨比）", "unit": "m", "need": ["span_m"],
        "ratio_range": (1 / 28, 1 / 11),  # 梁高/跨径经验带（等截面简支梁）
        "hint": "等截面简支梁高跨比常见 1/20~1/14（空心板偏小、T梁偏大）；变截面连续梁支点处另判",
    },
}
ALIASES = {
    "支座反力": "bearing_reaction", "单支座反力": "bearing_reaction",
    "桩长": "pile_length", "桩径": "pile_diameter",
    "配筋率": "reinforcement_ratio", "弯矩": "bending_moment",
    "挠跨比": "deflection_span_ratio", "挠度跨径比": "deflection_span_ratio",
    "挠度/跨径比": "deflection_span_ratio",
    "裂缝宽度": "crack_width", "最大裂缝宽度": "crack_width",
    "预应力钢束用量": "prestress_steel_per_m3", "钢束用量": "prestress_steel_per_m3",
    "钢筋用量": "rebar_per_m3", "普通钢筋用量": "rebar_per_m3",
    "梁高": "girder_depth",
}


def parse_ratio(v):
    """挠跨比统一成 分母 n（挠度=跨径/n）：接受 1/800、L/800、0.00125、800。"""
    if isinstance(v, str):
        s = v.strip().replace(" ", "")
        m = re.fullmatch(r"(?:1|L|l)/(\d+(?:\.\d+)?)", s)
        if m:
            return float(m.group(1))
        try:
            v = float(s)
        except ValueError:
            return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if v <= 0:
            return None
        return 1.0 / v if v < 1 else float(v)
    return None


def parse_value(item, rule_key):
    """返回值（已做明确的单位换算）或 None（无法解析）。"""
    v, unit = item.get("value"), str(item.get("unit") or "").strip()
    if rule_key == "deflection_span_ratio":
        return parse_ratio(v)
    if isinstance(v, str):
        try:
            v = float(v.replace(",", "").strip())
        except ValueError:
            return None
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return None
    v = float(v)
    if rule_key == "pile_diameter" and unit.lower() == "mm":
        v /= 1000.0
    if rule_key == "reinforcement_ratio" and unit in ("", "小数") and 0 < v < 0.1:
        v *= 100.0  # 0.011 这类小数口径换算为 %
    return v


def band_for(rule, span):
    for cap, lo, hi in rule["span_bands"]:
        if span <= cap:
            return lo, hi
    return rule["span_bands"][-1][1:]


def check(item):
    raw_type = str(item.get("type") or item.get("kind") or item.get("metric") or "")
    key = ALIASES.get(raw_type, raw_type)
    base = {"site": item.get("site") or item.get("bridge") or "",
            "name": item.get("name") or raw_type, "type": key,
            "value": item.get("value"), "unit": item.get("unit") or "",
            "context": item.get("context") or {}}
    if key not in RULES:
        return {**base, "status": "FLAG", "flag_kind": "无法判",
                "range": "", "note": f"未知 type「{raw_type}」，可用类型见 --help"}
    rule = RULES[key]
    ctx = base["context"] if isinstance(base["context"], dict) else {}
    v = parse_value(item, key)
    if v is None:
        return {**base, "status": "FLAG", "flag_kind": "异常", "range": "",
                "note": f"value「{item.get('value')}」无法解析为数值"}
    if v <= 0:
        return {**base, "status": "FLAG", "flag_kind": "异常", "range": "",
                "note": "数值为零或负数，疑填错/未计算"}
    missing = [k for k in rule["need"] if not ctx.get(k)]
    if missing:
        return {**base, "status": "FLAG", "flag_kind": "缺上下文无法判", "range": "",
                "note": f"缺上下文 {', '.join(missing)}（如跨径），无法判{rule['cn']}量级；补齐后重跑"}
    # 定经验带
    extra = ""
    if "span_bands" in rule:
        lo, hi = band_for(rule, float(ctx["span_m"]))
        extra = f"跨径{ctx['span_m']}m档"
    elif key == "girder_depth":
        span = float(ctx["span_m"])
        lo, hi = span * rule["ratio_range"][0], span * rule["ratio_range"][1]
        extra = f"跨径{span:g}m，高跨比 1/{span / v:.1f}" if v else ""
    elif key == "reinforcement_ratio":
        comp = str(ctx.get("component") or ctx.get("structure_type") or "")
        lo, hi = rule["range"]
        for kw, rng in rule["by_component"].items():
            if kw in comp:
                lo, hi = rng
                extra = f"构件「{comp}」"
                break
    else:
        lo, hi = rule["range"]
    range_txt = (f"经验量级 1/{hi:g}~1/{lo:g}（非规范限值）" if key == "deflection_span_ratio"
                 else f"经验量级 {lo:.3g}~{hi:.3g} {rule['unit']}（非规范限值）")
    if extra:
        range_txt += f"，{extra}"
    # 桩长无地质：量级可判、合理性不可判 —— 带内也 FLAG 提示补地质
    if key == "pile_length" and not (ctx.get("geology") or ctx.get("bearing_layer")):
        kind = "偏小" if v < lo else ("偏大" if v > hi else "缺上下文无法判")
        return {**base, "status": "FLAG", "flag_kind": kind, "range": range_txt,
                "note": f"桩长{v:g}m{'在经验带内，但' if lo <= v <= hi else '且'}缺地质/持力层上下文，"
                        "无法判是否合理，须结合地质剖面人工确认"}
    if v < lo:
        kind = "偏大" if key == "deflection_span_ratio" else "偏小"  # 分母小=挠度大
        return {**base, "status": "FLAG", "flag_kind": kind, "range": range_txt,
                "note": f"{rule['cn']}={item.get('value')}{base['unit']} {'挠度偏大（分母偏小）' if key == 'deflection_span_ratio' else '低于经验带下限'}；{rule['hint']}"}
    if v > hi:
        kind = "偏小" if key == "deflection_span_ratio" else "偏大"
        return {**base, "status": "FLAG", "flag_kind": kind, "range": range_txt,
                "note": f"{rule['cn']}={item.get('value')}{base['unit']} {'挠度偏小（分母偏大）' if key == 'deflection_span_ratio' else '高于经验带上限'}；{rule['hint']}"}
    return {**base, "status": "PASS", "flag_kind": "", "range": range_txt,
            "note": "量级未见明显异常（经验量级复核，不代替结构计算）"}


def main():
    ap = argparse.ArgumentParser(
        description="计算结果量级复核（经验量级、非规范限值，只做量级复核不代替结构计算，异常须人工确认）",
        epilog="例: python3 scripts/calc_check.py --input calc.json --out calc-check.json\n"
               "输入格式见 templates/calc.example.json；type 可用: " + "、".join(RULES))
    ap.add_argument("--input", required=True, help="calc.json（格式见 templates/calc.example.json）")
    ap.add_argument("--out", default=None, help="输出 JSON 路径（可选，含逐项 PASS/FLAG 与经验带）")
    a = ap.parse_args()
    if not os.path.isfile(a.input):
        sys.exit(f"找不到输入文件: {a.input}")
    try:
        data = json.load(open(a.input, encoding="utf-8"))
    except json.JSONDecodeError as e:
        sys.exit(f"输入不是合法 JSON: {e}")
    items = data.get("items") if isinstance(data, dict) else data
    if not items or not isinstance(items, list):
        sys.exit("calc.json 缺 items 列表（格式见 templates/calc.example.json）")
    results = [check(it) for it in items]
    flags = [r for r in results if r["status"] == "FLAG"]
    print("计算量级复核（经验量级、非规范限值；只做量级复核，不代替结构计算，FLAG 须人工确认）")
    for r in results:
        head = f"{r['status']} {r['site']} {r['name']} = {r['value']}{r['unit']}"
        print(head + (f" [{r['flag_kind']}]" if r["flag_kind"] else "")
              + f" —— {r['note']}" + (f"（{r['range']}）" if r["range"] else ""))
    print(f"\n共 {len(results)} 项：PASS {len(results) - len(flags)}，FLAG {len(flags)}"
          "（异常/偏大/偏小/缺上下文无法判，均须人工确认后再定性）。")
    if a.out:
        json.dump({"project": data.get("project", "") if isinstance(data, dict) else "",
                   "disclaimer": "经验量级复核，非规范限值，不代替结构计算，异常须人工确认",
                   "summary": {"total": len(results), "pass": len(results) - len(flags),
                               "flag": len(flags)},
                   "results": results},
                  open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("written:", a.out)


if __name__ == "__main__":
    main()
