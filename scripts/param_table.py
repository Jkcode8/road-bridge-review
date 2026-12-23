#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""关键参数三方对照表：说明 ↔ 图纸 ↔ 工程量表，自动判定矛盾。

用法:
  python3 scripts/param_table.py --input params.json --out 校审输出
  python3 scripts/param_table.py --input params.json --out 校审输出 --tol-abs 0.01 --tol-rel 0.001

输入 params.json 格式见 templates/params.example.json：
  {"project": "工程名",
   "tolerance": {"abs": 0.01, "rel": 0.001},          # 可选，数值容差
   "sites": [                                          # 每工点/桥一项（别名 bridges/items）
     {"name": "甲桥",
      "parameters": [
        {"label": "桥梁全长", "report": 48, "drawing": 42, "quantity": 42,
         "unit": "m", "source": "说明表3.2-1(p3)；图纸QL-01；工程量表第1页"},
        {"label": "上部结构形式", "report": "预应力混凝土空心板",
         "drawing": "预应力混凝土空心板", "quantity": null, "unit": "", "source": "..."}
      ]}]}

字段说明:
  label     参数名（必填）
  report    设计说明中的值（数值或文本；缺失填 null 或省略）
  drawing   图纸中的值（同上；可带单位后缀，如 "900cm"，会按 unit 换算）
  quantity  工程量表中的值（同上）
  unit      单位（可选，如 m / kN / %；文本参数留空）
  source    证据位置（可选，强烈建议填：说明页码/图号/工程量表页码）
  tolerance_abs / tolerance_rel  单参数容差（可选，覆盖全局）

判定规则:
  - 三方中至少两方有值才判定；数值按容差比较（|a-b| <= max(abs, rel*max(|a|,|b|)) 视为一致），
    长度单位 mm/cm/m/km 可自动换算到 unit；文本归一化后比较（全半角、大小写、空格、
    ×/x/*、罗马数字Ⅰ/Ⅱ/Ⅲ、连字符等差异不算矛盾）。
  - 与多数方不一致的一方标为矛盾单元格；无多数（如 48 vs 42 各一方）时双方都标。
  - 某方缺失不算矛盾，单独记为「缺失」；仅一方有值记为「仅一方，无法对照」。

输出（写到 --out 目录）:
  param-table.md    Markdown 对照表，矛盾单元格以 ⚠️ + 红色加粗标出
  param-table.json  结构化结果（含 conflict / conflict_cells 标记），供 assemble.py
                    --params 嵌入配图版 Word，也可直接把原始 params.json 给 assemble。

本脚本只做机械对照：数值须回原页逐字核对后填入，矛盾定性（重大/一般）由校审人判断。
"""
import argparse, json, os, re, sys, unicodedata

FIELDS = ["report", "drawing", "quantity"]
FIELD_CN = {"report": "说明", "drawing": "图纸", "quantity": "工程量"}
MISSING = {"", "-", "—", "–", "无", "未列", "未见", "null", "None", "/"}
LENGTH_TO_M = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0}
ROMAN = {"Ⅰ": "I", "Ⅱ": "II", "Ⅲ": "III", "Ⅳ": "IV", "Ⅴ": "V",
         "ⅰ": "I", "ⅱ": "II", "ⅲ": "III", "ⅳ": "IV", "ⅴ": "V"}


def is_missing(v):
    return v is None or (isinstance(v, str) and v.strip() in MISSING)


def parse_number(v, unit=""):
    """能解析为单个数值返回 float（按 unit 换算长度单位），否则 None。

    接受 42 / "42" / "42.0m" / "900cm" / "1,234.5" / "+42"；
    "3×13"、"K0+010" 这类复合文本返回 None，走文本比较。
    """
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if not isinstance(v, str):
        return None
    s = unicodedata.normalize("NFKC", v).strip().replace(",", "").replace("，", "")
    m = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*([a-zA-Z%‰°]{0,4})", s)
    if not m:
        return None
    num, suffix = float(m.group(1)), m.group(2).lower()
    unit = (unit or "").strip().lower()
    if suffix and unit and suffix != unit:
        if suffix in LENGTH_TO_M and unit in LENGTH_TO_M:
            return num * LENGTH_TO_M[suffix] / LENGTH_TO_M[unit]
        return None  # 单位对不上（如值带 kN 而 unit 是 m），不硬比，走文本
    return num


def normalize_text(v):
    """文本归一化：全半角/大小写/空格/乘号/罗马数字/连字符等书写差异抹平。"""
    s = unicodedata.normalize("NFKC", str(v))
    for k, r in ROMAN.items():
        s = s.replace(k, r)
    s = s.lower()
    s = re.sub(r"[\s　]+", "", s)
    s = s.replace("×", "x").replace("*", "x").replace("✕", "x")
    s = re.sub(r"[—–\-~～]", "-", s)
    s = s.replace("（", "(").replace("）", ")").replace("：", ":")
    s = s.replace("，", ",").replace("；", ";").replace("。", ".")
    s = re.sub(r"\.0+(?=[^0-9]|$)", "", s)          # 42.0 与 42 视为同值（文本路径兜底）
    return s.strip(" .;,")


def display(v):
    if is_missing(v):
        return "—"
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def values_equal(a, b, unit, tol_abs, tol_rel):
    na, nb = parse_number(a, unit), parse_number(b, unit)
    if na is not None and nb is not None:
        return abs(na - nb) <= max(tol_abs, tol_rel * max(abs(na), abs(nb)))
    return normalize_text(a) == normalize_text(b)


def evaluate_param(p, tol_abs, tol_rel):
    unit = str(p.get("unit") or "")
    ta = float(p.get("tolerance_abs", tol_abs))
    tr = float(p.get("tolerance_rel", tol_rel))
    present = [f for f in FIELDS if not is_missing(p.get(f))]
    # 等值分组（贪心：与组内任一成员等值即入组）
    groups = []
    for f in present:
        for g in groups:
            if values_equal(p[f], p[g[0]], unit, ta, tr):
                g.append(f)
                break
        else:
            groups.append([f])
    conflict = len(groups) > 1
    conflict_cells = []
    if conflict:
        biggest = max(len(g) for g in groups)
        # 多数方为共识，不标；无多数（各组等大）时全部标
        for g in groups:
            if len(g) < biggest or biggest == 1:
                conflict_cells.extend(g)
    missing = [f for f in FIELDS if f not in present]
    if conflict:
        status = "conflict"
        vals = "、".join(f"{FIELD_CN[f]}={display(p[f])}" for f in present)
        note = f"三方不一致：{vals}" + (f"；{('、'.join(FIELD_CN[f] for f in missing))}缺失" if missing else "")
    elif len(present) >= 2:
        status = "consistent" if not missing else "consistent_missing"
        note = "一致" if not missing else f"已列各方一致；{'、'.join(FIELD_CN[f] for f in missing)}缺失，须确认是未列还是漏列"
    elif len(present) == 1:
        status = "insufficient"
        note = f"仅{FIELD_CN[present[0]]}有值，无法三方对照"
    else:
        status = "insufficient"
        note = "三方均未填值"
    return {
        "label": str(p["label"]),
        "unit": unit,
        "source": str(p.get("source") or ""),
        "values": {f: (None if is_missing(p.get(f)) else p.get(f)) for f in FIELDS},
        "display": {f: display(p.get(f)) for f in FIELDS},
        "conflict": conflict,
        "conflict_cells": [f for f in FIELDS if f in conflict_cells],
        "missing_cells": missing,
        "status": status,
        "note": note,
    }


def evaluate(data, tol_abs=None, tol_rel=None):
    """原始 params dict -> 结构化对照结果 dict（param-table.json 的内容）。"""
    if isinstance(data, list):
        data = {"sites": data}
    if not isinstance(data, dict):
        sys.exit("params.json 顶层应为对象（含 sites 列表）或工点列表")
    sites_in = data.get("sites") or data.get("bridges") or data.get("items")
    if not sites_in or not isinstance(sites_in, list):
        sys.exit("params.json 缺 sites 列表（每工点/桥一项，格式见 templates/params.example.json）")
    tol = data.get("tolerance") or {}
    ta = float(tol_abs if tol_abs is not None else tol.get("abs", 0.01))
    tr = float(tol_rel if tol_rel is not None else tol.get("rel", 0.001))
    sites, n_param, n_conf, n_miss = [], 0, 0, 0
    for i, s in enumerate(sites_in, 1):
        if not isinstance(s, dict) or not s.get("name"):
            sys.exit(f"第{i}个工点缺 name")
        params_in = s.get("parameters") or s.get("params")
        if not params_in or not isinstance(params_in, list):
            sys.exit(f"工点「{s['name']}」缺 parameters 列表")
        params = []
        for j, p in enumerate(params_in, 1):
            if not isinstance(p, dict) or not p.get("label"):
                sys.exit(f"工点「{s['name']}」第{j}个参数缺 label")
            if not any(f in p for f in FIELDS):
                sys.exit(f"工点「{s['name']}」参数「{p['label']}」缺 report/drawing/quantity（缺失填 null）")
            ep = evaluate_param(p, ta, tr)
            params.append(ep)
            n_param += 1
            n_conf += ep["conflict"]
            n_miss += bool(ep["missing_cells"])
        sites.append({"name": str(s["name"]), "parameters": params})
    return {
        "project": str(data.get("project") or ""),
        "generated_by": "param_table.py",
        "tolerance": {"abs": ta, "rel": tr},
        "summary": {"sites": len(sites), "parameters": n_param,
                    "conflicts": n_conf, "with_missing": n_miss,
                    "consistent": n_param - n_conf},
        "sites": sites,
    }


def load_params(path, tol_abs=None, tol_rel=None):
    """读 params.json 或已判定的 param-table.json，统一返回结构化结果。"""
    try:
        data = json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"找不到参数文件: {path}")
    except json.JSONDecodeError as e:
        sys.exit(f"参数文件不是合法 JSON（{path}）: {e}")
    # 已是 param_table 输出（含 conflict 标记）则直接用，避免重复判定改掉标记
    sites = data.get("sites") if isinstance(data, dict) else None
    if sites and all(isinstance(s, dict) and s.get("parameters") and
                     all("conflict" in p for p in s["parameters"]) for s in sites):
        if tol_abs is None and tol_rel is None:
            return data
    return evaluate(data, tol_abs, tol_rel)


def _md_cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_md(result):
    s = result["summary"]
    lines = [f"# 关键参数三方对照表{('（' + result['project'] + '）') if result.get('project') else ''}",
             "",
             f"共 {s['sites']} 个工点、{s['parameters']} 项参数：⚠️ 矛盾 {s['conflicts']} 项，"
             f"含缺失 {s['with_missing']} 项。矛盾单元格以 ⚠️ 红色加粗标出（与多数方不一致的一方；"
             f"无多数时各方都标）。数值容差 abs={result['tolerance']['abs']}、rel={result['tolerance']['rel']}；"
             "缺失不算矛盾，须确认是未列还是漏列。矛盾定性由校审人判断。",
             ""]
    for site in result["sites"]:
        lines += [f"## {site['name']}", "",
                  "| 参数 | 说明 | 图纸 | 工程量 | 单位 | 判定 | 证据位置 |",
                  "|---|---|---|---|---|---|---|"]
        for p in site["parameters"]:
            cells = []
            for f in FIELDS:
                v = _md_cell(p["display"][f])
                if f in p["conflict_cells"]:
                    v = f'<span style="color:#c00000"><b>⚠️ {v}</b></span>'
                cells.append(v)
            verdict = "⚠️ 矛盾" if p["conflict"] else ("缺失/无法对照" if p["status"] == "insufficient"
                        else ("一致（有缺失）" if p["missing_cells"] else "一致"))
            lines.append(f"| {_md_cell(p['label'])} | {cells[0]} | {cells[1]} | {cells[2]} | "
                         f"{_md_cell(p['unit'])} | {verdict} | {_md_cell(p['source'])} |")
        lines.append("")
    conflicts = [(site["name"], p) for site in result["sites"]
                  for p in site["parameters"] if p["conflict"]]
    lines += ["## 矛盾清单（逐项定案后同步修改说明/图纸/工程量表）", ""]
    if conflicts:
        for name, p in conflicts:
            lines.append(f"- ⚠️ {name} · {p['label']}：{p['note']}"
                         + (f"（{p['source']}）" if p["source"] else ""))
    else:
        lines.append("- 无矛盾项。")
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(
        description="关键参数三方对照（说明↔图纸↔工程量表）：判定矛盾，输出 param-table.md + param-table.json",
        epilog="例: python3 scripts/param_table.py --input params.json --out 校审输出")
    ap.add_argument("--input", required=True,
                    help="params.json（格式见 templates/params.example.json）；也可传已生成的 param-table.json 重新出表")
    ap.add_argument("--out", default=".",
                    help="输出目录（不存在会自动建），内含 param-table.md 与 param-table.json，默认当前目录")
    ap.add_argument("--tol-abs", type=float, default=None,
                    help="数值绝对容差（覆盖 params.json 的 tolerance.abs，默认 0.01）")
    ap.add_argument("--tol-rel", type=float, default=None,
                    help="数值相对容差（覆盖 params.json 的 tolerance.rel，默认 0.001）")
    a = ap.parse_args()
    result = load_params(a.input, a.tol_abs, a.tol_rel)
    os.makedirs(a.out, exist_ok=True)
    md_path = os.path.join(a.out, "param-table.md")
    json_path = os.path.join(a.out, "param-table.json")
    open(md_path, "w", encoding="utf-8").write(render_md(result))
    json.dump(result, open(json_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    s = result["summary"]
    for site in result["sites"]:
        for p in site["parameters"]:
            if p["conflict"]:
                print(f"⚠️ 矛盾 {site['name']} · {p['label']}：{p['note']}")
    print(f"共 {s['parameters']} 项参数，矛盾 {s['conflicts']} 项，含缺失 {s['with_missing']} 项。")
    print(f"完成: {md_path}\n完成: {json_path}")
    print("下一步: 把 param-table.md 并入 brief/校审意见；组 Word 时给 assemble.py 加 --params "
          f"{json_path}（或原始 params.json），矛盾单元格会自动红底标出。")


if __name__ == "__main__":
    main()
