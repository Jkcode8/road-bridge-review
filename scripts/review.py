#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""路桥校审一键入口：提取 + 三方对照线索 + 规范引用抽取 + 任务简报。

用法（同事只需这一条）:
  python3 scripts/review.py --report 说明.docx --drawings 图纸.pdf --out 输出目录

跑完后把 输出目录/brief.md 发给智能体（或让智能体读它），智能体按简报继续
判断、分级、联网核规范、组四件套。原始文件只读，不会被改动。

依赖: Python 3.10+，pip install -r requirements.txt
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEPS = {"pymupdf": "pymupdf", "docx": "python-docx", "PIL": "pillow", "lxml": "lxml"}


def check_deps():
    missing = []
    for mod, pkg in DEPS.items():
        try:
            __import__(mod)
        except ImportError:
            missing.append(pkg)
    if missing:
        print("缺依赖:", " ".join(missing))
        print("复制这条命令安装（在 skill 根目录执行）:")
        print("  pip install -r requirements.txt")
        print("或只装缺的:")
        print("  pip install " + " ".join(missing))
        sys.exit(2)


def run(script, *args):
    cmd = [sys.executable, os.path.join(HERE, script), *args]
    print("\n$ " + " ".join(cmd[1:]))
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout.rstrip())
    if r.returncode != 0:
        print(r.stderr.rstrip(), file=sys.stderr)
        sys.exit(f"{script} 失败（退出码 {r.returncode}），先解决上面的报错再重跑。")
    return r.stdout


def main():
    ap = argparse.ArgumentParser(
        description="路桥校审一键入口：一条命令跑完提取、三方对照线索、规范引用抽取，生成 brief.md 任务简报",
        epilog="例: python3 scripts/review.py --report 说明.docx --drawings 图纸.pdf --out 校审输出")
    ap.add_argument("--report", required=True, help="设计说明 Word（.docx；.doc 请先另存为 .docx）")
    ap.add_argument("--drawings", required=True, help="图纸 PDF（含工程量表）")
    ap.add_argument("--out", required=True, help="输出目录（不存在会自动建）")
    ap.add_argument("--dpi", type=int, default=180, help="图纸渲染分辨率，默认180，小字页可后用 extract.py --dpi 300 复渲")
    a = ap.parse_args()

    for p, what in [(a.report, "说明"), (a.drawings, "图纸")]:
        if not os.path.isfile(p):
            sys.exit(f"找不到{what}文件: {p}")
    if not a.report.lower().endswith(".docx"):
        sys.exit("说明必须是 .docx（.doc 请先在 Word 里另存为 .docx）")
    check_deps()

    work = os.path.join(a.out, "work")
    os.makedirs(work, exist_ok=True)

    run("extract.py", "--pdf", a.drawings, "--docx", a.report, "--out", work, "--dpi", str(a.dpi))
    manifest = json.load(open(os.path.join(work, "manifest.json"), encoding="utf-8"))
    texts = [m["text"] for m in manifest]

    cross_json = os.path.join(work, "cross.json")
    run("cross_check.py", "--text", *texts, "--out", cross_json)
    std_json = os.path.join(work, "standards.json")
    run("standards_check.py", "--text", *texts, "--out", std_json)

    cross = json.load(open(cross_json, encoding="utf-8"))
    stds = json.load(open(std_json, encoding="utf-8"))
    multi = {k: v["distinct_values"] for k, v in cross.items() if len(v["distinct_values"]) > 1}
    pages = next((m.get("pages") for m in manifest if m["kind"] == "pdf"), "?")

    brief = f"""# 路桥校审任务简报（review.py 自动生成）

## 输入文件
- 设计说明: {os.path.abspath(a.report)}
- 图纸: {os.path.abspath(a.drawings)}（{pages} 页）
- 原始文件只读，标注/批注一律做副本。

## 已自动跑完的机械活（结果在 work/ 下）
- `work/manifest.json` + 逐页文本 `work/*.txt` + 逐页渲染图 `work/pages/*.png`
- `work/cross.json`——关键参数三方对照线索（多值=可能矛盾，须回原页核对）
- `work/standards.json`——引用规范清单共 {len(stds)} 项（状态待联网核查）

## 三方对照多值线索（优先核这些）
"""
    if multi:
        for k, vs in multi.items():
            brief += f"- {k}: {' / '.join(vs)}\n"
    else:
        brief += "- 未抽到多值参数（CAD 图面文字多为图形，仍须看渲染图目视核对）\n"
    scan = next((m.get("scan_pages") or [] for m in manifest if m["kind"] == "pdf"), [])
    ocrp = next((m.get("ocr_pages") or [] for m in manifest if m["kind"] == "pdf"), [])
    if scan:
        brief += f"\n## 扫描页提示\n- 无文字层页: {scan}；其中 OCR 识别页: {ocrp or '无'}（OCR 数字易错，结论须回渲染图目视复核；未 OCR 页只能目视）\n"
    brief += f"""
## 引用规范（共 {len(stds)} 项，本地库已判定/需联网核实见下）
"""
    for s in stds:
        brief += f"- {s['code']} {s.get('name_in_file','')}（出现 {s['mentions']} 次）→ {s.get('status','需联网核实')} {s.get('current','')}\n"
    brief += """
## 关键参数对照表（说明 ↔ 图纸 ↔ 工程量表，必做）
1. 按 templates/params.example.json 格式填 params.json：每工点/桥一项（name），
   parameters 逐项填 label、report（说明值）、drawing（图纸值）、quantity（工程量值）、
   unit、source（证据位置：说明页码/图号/工程量表页码）。数值回原页逐字核对后填，
   某方未列填 null（不要猜、不要抄另一方凑齐）；关键参数至少覆盖桥长/跨径/桥宽/
   上部结构/台墩型/桩长桩径/支座/伸缩缝/铺装/荷载/抗震/洪水位通航等。
2. 跑 `python3 scripts/param_table.py --input params.json --out <输出目录>`，
   得 param-table.md（矛盾单元格 ⚠️ 红色标出）+ param-table.json（结构化含 conflict 标记）。
3. 把 param-table.md 的对照表与矛盾清单并入本 brief 的核查结论：每项矛盾回原页复核后
   定性分级、写成 issues.json 条目（编号与对照表矛盾项对应）；缺失项确认是未列还是漏列。
4. 组配图版 Word 时给 assemble.py 加 `--params <输出目录>/param-table.json`
   （或原始 params.json，脚本自动判定），总体评价后会自动插入「关键参数三方对照表」，
   矛盾单元格红底+粗体；不加 --params 则与旧版一致。

## 请智能体继续做（读 skill 根目录 SKILL.md，按 references/checklist.md 逐项查）
1. 盘点：工程名/阶段/设计单位/日期，说明与图纸不一致本身就是重大问题。
2. 三方对照：上面多值线索逐条回原页（渲染图）核对定性，并按上一节填 params.json 跑 param_table.py
   生成关键参数对照表；再查完整性、防洪/通航/抗震/参数表、套图残留。
3. 工程量量级：把工程量表关键量填入 templates/quantities.example.json 格式，跑 scripts/quantity_check.py。
4. 规范核查：本地库已判定项抽查来源；「需联网核实/版本不符」逐项联网查（全国标准信息公共服务平台/部委公告），废止/写错标出，核不到明说「未核实」，不编条文。
5. 写意见：按 templates/issue-template.md，重大 M-/一般 G-/建议 S- 编号，每条带页码/图号证据、一句问设计方的话。
6. 组四件套（规格见 references/output-spec.md）：条目写成 issues.json（templates/issues.example.json），
   跑 scripts/assemble.py --issues issues.json --params <输出目录>/param-table.json --out <输出目录>
   自动生成配图版 Word（含关键参数三方对照表，矛盾红底）+ 先看清单；
   图纸标注版 PDF（scripts/pdf_annotate.py）、报告批注版 Word（scripts/word_comment.py，不改设计数字；
   无歧义错别字可用 scripts/word_revise.py 修订模式改，设计数字绝不修订）。
   配图用 scripts/crop_annotate.py 红框标注，路径填进条目 image。
7. 交付前自检：红框位置放大看过、编号四件套一致、推测项已标注、报告留「复核人/日期」栏。

红线：本 skill 是校审助手不是校审人，结论须工程师复核签字；规范现查现引；每条结论标页码/图号。
"""
    brief_path = os.path.join(a.out, "brief.md")
    open(brief_path, "w", encoding="utf-8").write(brief)
    print(f"\n完成。任务简报: {brief_path}")
    print("下一步: 把 brief.md 发给你的智能体，说「按简报做路桥校审，交付四件套」。")
    print(f"多值线索 {len(multi)} 类，引用规范 {len(stds)} 项待联网核查。")


if __name__ == "__main__":
    main()
