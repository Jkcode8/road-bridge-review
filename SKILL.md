---
name: road-bridge-review
description: 路桥专业成果校审（初步设计/施工图）。用户发来设计说明 Word + 图纸 PDF，要求校审/审图/查矛盾/核规范版本/做标注版时使用。产出四件套：配图版校审意见 Word、图纸标注版 PDF、报告批注版 Word、一页先看清单。
---

# 路桥校审（v5）

说明 ↔ 图纸 ↔ 工程量表三方对照，查矛盾、缺失、量级错误、规范引用问题，
按重大/一般/建议分级，每条带页码/图号证据和配图。

## 触发

发来路桥说明（.docx）+ 图纸 PDF 说校审/审图/查问题/核规范，即用本 skill。
不适用：结构计算（只做量级复核，见步骤3）、地质、水文；**概算勾稽明确不在范围内**（只核工程数量勾稽、不核价）。无资料时只列「未核到、需补」，不假装审过。

## 输入

必需：设计说明 .docx、图纸 PDF（含工程量表）。可选：计算书/水文/地质/概算、审查阶段
（未说明从图框判断并在报告声明）。工程名/阶段说明与图纸不一致，本身就是重大问题。

## 步骤

1. **一键跑机械活**（提取文本+渲染、三方对照线索、规范引用抽取，生成简报）：
   ```bash
   pip install -r requirements.txt   # 首次，Python 3.10+
   python3 scripts/review.py --report 说明.docx --drawings 图纸.pdf --out 校审输出
   ```
   读 `校审输出/brief.md` 继续。脚本输出只是线索，结论必须回原页（渲染图）核对；
   CAD 图面文字多为图形，图纸侧参数靠渲染图目视，小字放大 300dpi 看，读不清声明「小字辨读」。
2. **逐项查**：初步设计按 `references/checklist.md`，施工图按 `references/checklist-construction.md`
   （钢筋图/构造/大样/材料表勾稽；分级与三方对照仍用 checklist.md）。关键参数填
   `templates/params.example.json` 格式跑 `scripts/param_table.py` 成三方对照表（矛盾标红），并入 brief 与配图版。
   有 DWG/DXF 时跑 `scripts/dwg_extract.py`（可选依赖 ezdxf；DWG 先转 DXF，脚本给指引）抽图层文字作线索。
3. **工程量与计算量级**：关键量按 `templates/quantities.example.json` 填跑 `scripts/quantity_check.py`；
   有计算书时关键结果按 `templates/calc.example.json` 填跑 `scripts/calc_check.py`——只做经验量级复核、
   非规范限值、不代替结构计算，FLAG 须人工确认。
4. **规范核查**：先查本地库 `references/standards-db.json`（standards_check 已判定现行/废止/版本不符），
   「需联网核实/版本不符」再逐项联网查（全国标准信息公共服务平台/部委公告优先），
   分已废止/版本不全/名称写错/漏引/现行；征求意见稿不得作依据。扫描页 OCR 文字只作线索，数字回渲染图复核。
5. **写意见**：按 `templates/issue-template.md`，编号重大 `M-`/一般 `G-`/建议 `S-` 四件套共用；
   区分「明确矛盾/写错」「缺失无法判断」「推测（标注，须设计确认）」；总体评价先行。
6. **组四件套**（规格 `references/output-spec.md`）：先把条目写成 issues.json（格式 `templates/issues.example.json`），
   跑 `scripts/assemble.py --issues issues.json --params param-table.json --out 校审输出` 自动生成配图版 Word（含关键参数三方对照表，矛盾红底）+ 一页先看清单
   （配图先用 `scripts/crop_annotate.py` 红框截图，路径填进条目 image）；图纸标注版 PDF（`scripts/pdf_annotate.py`）、
   报告批注版 Word（`scripts/word_comment.py`；无歧义错别字/标点/规范年版补全可用 `scripts/word_revise.py`
   修订模式改，格式 `templates/revisions.example.json`——设计数字、参数、结论绝不修订，只批注）。
   验证安装/流程用 `examples/` 虚构工程对照 `examples/expected.md`。
7. **自检再交付**：每条有页码/图号证据且数值逐字核对；红框放大看过框对位置；编号一致无重缺；
   规范结论有出处；推测已标注；含审查范围/局限/需澄清/复核人栏；原文件未改。

## 输出四件套

1. 配图版校审意见 Word——每条重大/一般问题旁贴红框问题截图
2. 图纸标注版 PDF——原图红框批注+编号，末尾标注索引页
3. 报告批注版 Word——原文批注；修订只改无歧义文字错误
4. 一页先看清单——重大问题按处理顺序分组，每条一句可直接问设计方的话

## 红线

- **助手非校审人**：结论须工程师复核签字，报告保留「复核人/日期」栏。
- **规范现查现引**：原文不整段收录，只引编号/名称/版本状态/出处；核不到明说「未核实」，不编条文号和限值。
- **标页码图号**：无证据不下结论；不改设计数字；原文件只读，标注批注做副本。
- 分级拿不准降一级并说明；量级问题给估算依据，不只说「不合理」。

细节：`references/checklist.md`（初步设计清单）、`references/checklist-construction.md`（施工图清单）、`references/output-spec.md`（四件套规格）、`mcp/`（MCP server，12 工具，判断层不进 MCP，接入见 mcp/README.md）、
`templates/`（条目模板与脚本输入样例）。各脚本 `--help` 有参数说明，坐标一律归一化 (x0,y0,x1,y1)。
