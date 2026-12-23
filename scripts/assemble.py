#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自动组装：issues.json -> 配图版校审意见 Word + 一页先看清单 HTML。

用法:
  python3 scripts/assemble.py --issues issues.json --out 校审输出
  python3 scripts/assemble.py --issues issues.json --project "某工程" --out 校审输出
  python3 scripts/assemble.py --issues issues.json --params param-table.json --out 校审输出

--params 可选：关键参数三方对照表（param_table.py 输出的 param-table.json，
或原始 params.json，脚本会自动判定矛盾，格式见 templates/params.example.json）。
给了 --params 时在总体评价后插入「关键参数三方对照表」（每工点一表，
说明/图纸/工程量并排，矛盾单元格红色底纹+粗体）；不给时行为与 v4 完全一致。

issues.json 格式见 templates/issues.example.json：
  {"project": "工程名", "date": "2026-01-01", "overview": "总体评价",
   "issues": [{"code":"M-01","level":"重大","title":"...","location":"说明p3；图纸QL-01",
               "problem":"...","suggestion":"...","question":"问设计方的话",
               "image":"figs/M-01.png","caption":"图注"}]}
level 可省略，按编号前缀推断（M=重大 G=一般 S=建议）。image 可选，
相对路径按 issues.json 所在目录解析；配图贴在对应条目下。
输出: <out>/配图版校审意见.docx、<out>/先看清单.html
"""
import argparse, html, json, os, sys
from collections import Counter

LEVELS = ["重大", "一般", "建议"]
PREFIX = {"M": "重大", "G": "一般", "S": "建议"}


def load(path):
    data = json.load(open(path, encoding="utf-8"))
    if isinstance(data, list):
        data = {"issues": data}
    issues = data.get("issues") or []
    if not issues:
        sys.exit("issues.json 里没有条目（issues 为空）")
    for i, it in enumerate(issues, 1):
        for k in ("code", "title", "problem"):
            if not it.get(k):
                sys.exit(f"第{i}条缺字段 {k}，请按 templates/issues.example.json 补齐")
        it["level"] = it.get("level") or PREFIX.get(it["code"][:1].upper(), "一般")
        if it["level"] not in LEVELS:
            sys.exit(f"{it['code']} level 应为 重大/一般/建议，实际: {it['level']}")
    order = {lv: n for n, lv in enumerate(LEVELS)}
    issues.sort(key=lambda x: (order[x["level"]], x["code"]))
    data["issues"] = issues
    return data


def load_params(path):
    """--params 文件 -> 结构化对照结果；param-table.json 直接用，params.json 自动判定。"""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        import param_table
    except ImportError:
        sys.exit("找不到同目录 param_table.py，无法处理 --params（请与 assemble.py 放在同一 scripts/ 目录）")
    return param_table.load_params(path)


def _set_cell(cell, text, bold=False, red=False, shade=None, size=9):
    from docx.shared import Pt, RGBColor
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    cell.text = ""
    cell.paragraphs[0].clear()
    run = cell.paragraphs[0].add_run(str(text))
    run.bold = bold
    run.font.size = Pt(size)
    if red:
        run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
    if shade:
        tc_pr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), shade)
        tc_pr.append(shd)


def add_param_tables(doc, params):
    """总体评价后插入关键参数三方对照表：每工点一表，矛盾单元格红底+粗体。"""
    summary = params.get("summary") or {}
    doc.add_heading("关键参数三方对照表", 1)
    doc.add_paragraph(
        f"说明 ↔ 图纸 ↔ 工程量表逐项对照，共 {summary.get('parameters', '?')} 项参数、"
        f"矛盾 {summary.get('conflicts', '?')} 项（矛盾单元格红色底纹标出，为与多数方不一致的一方；"
        "无多数时各方都标）。缺失不算矛盾，须确认是未列还是漏列；矛盾定性见后文条目。")
    for site in params.get("sites") or []:
        doc.add_heading(str(site.get("name") or ""), 2)
        rows = site.get("parameters") or []
        has_source = any(p.get("source") for p in rows)
        headers = ["参数", "说明", "图纸", "工程量", "单位", "判定"] + (["证据位置"] if has_source else [])
        tab = doc.add_table(rows=1, cols=len(headers)); tab.style = "Table Grid"
        for j, h in enumerate(headers):
            _set_cell(tab.rows[0].cells[j], h, bold=True, shade="D9D9D9")
        for p in rows:
            cells = tab.add_row().cells
            disp = p.get("display") or {}
            conflict_cells = p.get("conflict_cells") or []
            _set_cell(cells[0], p.get("label", ""))
            for j, field in enumerate(("report", "drawing", "quantity"), 1):
                bad = field in conflict_cells
                _set_cell(cells[j], ("⚠️ " if bad else "") + str(disp.get(field, "—")),
                          bold=bad, red=bad, shade="FFC7CE" if bad else None)
            _set_cell(cells[4], p.get("unit", ""))
            verdict = "⚠️ 矛盾" if p.get("conflict") else (
                "缺失/无法对照" if p.get("status") == "insufficient" else
                ("一致（有缺失）" if p.get("missing_cells") else "一致"))
            _set_cell(cells[5], verdict, bold=bool(p.get("conflict")),
                      red=bool(p.get("conflict")), shade="FFC7CE" if p.get("conflict") else None)
            if has_source:
                _set_cell(cells[6], p.get("source", ""), size=8)


def build_docx(data, project, date, base, out_path, params=None):
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    doc = Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Cm(2); s.left_margin = s.right_margin = Cm(2.2)
    st = doc.styles["Normal"]; st.font.name = "宋体"; st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(docx_qn(), "宋体")
    counts = Counter(i["level"] for i in data["issues"])

    t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run(f"{project}\n路桥专业成果校审意见"); r.bold = True; r.font.size = Pt(20)
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(f"审查日期：{date}　重大 {counts['重大']} 条 / 一般 {counts['一般']} 条 / 建议 {counts['建议']} 条")
    doc.add_paragraph("本意见由校审助手辅助生成，结论须经工程师复核签字后生效。", style="Intense Quote") \
        if "Intense Quote" in [s.name for s in doc.styles] else doc.add_paragraph("本意见由校审助手辅助生成，结论须经工程师复核签字后生效。")

    doc.add_heading("总体评价", 1)
    doc.add_paragraph(data.get("overview") or "（未填写总体评价）")

    if params:
        add_param_tables(doc, params)

    doc.add_heading("问题汇总表", 1)
    tab = doc.add_table(rows=1, cols=4); tab.style = "Table Grid"
    for j, h in enumerate(["编号", "级别", "标题", "证据位置"]):
        tab.rows[0].cells[j].text = h
    for it in data["issues"]:
        c = tab.add_row().cells
        c[0].text, c[1].text, c[2].text, c[3].text = it["code"], it["level"], it["title"], it.get("location", "")

    for lv in LEVELS:
        items = [i for i in data["issues"] if i["level"] == lv]
        if not items:
            continue
        doc.add_heading(f"{lv}问题（{len(items)}条）", 1)
        for it in items:
            h = doc.add_heading(f"{it['code']} {it['title']}", 2)
            if lv == "重大":
                for r in h.runs: r.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
            if it.get("location"):
                doc.add_paragraph(f"证据位置：{it['location']}")
            doc.add_paragraph(it["problem"])
            if it.get("suggestion"):
                doc.add_paragraph(f"修改建议：{it['suggestion']}")
            if it.get("question"):
                q = doc.add_paragraph()
                r = q.add_run(f"问设计方：{it['question']}"); r.italic = True
            img = it.get("image") or ""
            if img:
                pth = img if os.path.isabs(img) else os.path.join(base, img)
                if os.path.isfile(pth):
                    doc.add_picture(pth, width=Cm(14))
                    cap = it.get("caption") or f"{it['code']} 问题截图"
                    cp = doc.add_paragraph(cap); cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for r in cp.runs: r.font.size = Pt(9)
                else:
                    print(f"警告: {it['code']} 配图不存在，跳过: {pth}", file=sys.stderr)

    doc.add_heading("需设计方澄清事项", 1)
    for it in data["issues"]:
        if it.get("question"):
            doc.add_paragraph(f"{it['code']} {it['question']}", style="List Number")
    doc.add_heading("审查范围与局限", 1)
    doc.add_paragraph(data.get("scope") or "审查对象为委托方提供的设计说明与图纸；未提供资料（地质/计算书/水文/概算等）未核，列入需补清单。规范版本以联网核查出处为准，未核实项已在条目中标注。")
    doc.add_heading("复核栏", 1)
    tab = doc.add_table(rows=1, cols=4); tab.style = "Table Grid"
    for j, h in enumerate(["校审人", "日期", "复核人", "日期"]):
        tab.rows[0].cells[j].text = h
    tab.add_row()
    doc.save(out_path)


def docx_qn():
    from docx.oxml.ns import qn
    return qn("w:eastAsia")


def build_html(data, project, date, out_path):
    counts = Counter(i["level"] for i in data["issues"])
    major = [i for i in data["issues"] if i["level"] == "重大"]
    rows = "\n".join(
        f"<li><b>{html.escape(i['code'])} {html.escape(i['title'])}</b>"
        f"<div class=q>问：{html.escape(i.get('question') or i.get('suggestion') or '')}</div></li>"
        for i in major) or "<li>无重大问题</li>"
    others = "\n".join(
        f"<li>{html.escape(i['code'])} {html.escape(i['title'])}</li>"
        for i in data["issues"] if i["level"] != "重大")
    page = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>{html.escape(project)} 校审先看清单</title>
<style>body{{font-family:"Microsoft YaHei",sans-serif;max-width:820px;margin:24px auto;padding:0 16px;line-height:1.6}}
h1{{font-size:20px}} .meta{{color:#555}} li{{margin:10px 0}} .q{{color:#b00}}
@media print{{body{{margin:0}}}}</style></head><body>
<h1>{html.escape(project)} — 校审先看清单</h1>
<p class="meta">{html.escape(date)}　重大 {counts['重大']} 条 / 一般 {counts['一般']} 条 / 建议 {counts['建议']} 条。先处理下面重大问题，每条附一句可直接问设计方的话。</p>
<h2>重大问题（先定案）</h2><ol>{rows}</ol>
<h2>一般与建议（条目一览，详见配图版 Word）</h2><ul>{others}</ul>
<p class="meta">本清单由校审助手生成，结论须工程师复核签字。</p>
</body></html>"""
    open(out_path, "w", encoding="utf-8").write(page)


def main():
    ap = argparse.ArgumentParser(description="issues.json 自动组装配图版校审意见 Word + 一页先看清单 HTML",
        epilog="例: python3 scripts/assemble.py --issues issues.json --out 校审输出")
    ap.add_argument("--issues", required=True, help="问题条目 JSON（格式见 templates/issues.example.json）")
    ap.add_argument("--params", default=None,
                    help="可选：关键参数三方对照表，param_table.py 输出的 param-table.json 或原始 params.json"
                         "（自动判定矛盾）；给了就在总体评价后插入对照表，矛盾单元格红底+粗体，不给与 v4 一致")
    ap.add_argument("--project", default=None, help="项目名（缺省取 issues.json 的 project）")
    ap.add_argument("--date", default=None, help="审查日期（缺省取 issues.json 的 date）")
    ap.add_argument("--out", required=True, help="输出目录（不存在会自动建）")
    a = ap.parse_args()
    if not os.path.isfile(a.issues):
        sys.exit(f"找不到 issues 文件: {a.issues}")
    data = load(a.issues)
    params = load_params(a.params) if a.params else None
    project = a.project or data.get("project") or "路桥工程"
    date = a.date or data.get("date") or ""
    os.makedirs(a.out, exist_ok=True)
    docx_path = os.path.join(a.out, "配图版校审意见.docx")
    html_path = os.path.join(a.out, "先看清单.html")
    build_docx(data, project, date, os.path.dirname(os.path.abspath(a.issues)), docx_path, params=params)
    build_html(data, project, date, html_path)
    print(f"完成: {docx_path}\n完成: {html_path}\n共 {len(data['issues'])} 条")
    if params:
        s = params.get("summary") or {}
        print(f"已插入关键参数三方对照表：{s.get('parameters', '?')} 项参数，矛盾 {s.get('conflicts', '?')} 项（红底标出）")


if __name__ == "__main__":
    main()
