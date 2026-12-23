# 路桥专业成果校审 Skill（v1）

给智能体用的路桥设计文件校审工具包：说明 Word + 图纸 PDF 进，
配图版校审意见 / 图纸标注版 / 报告批注版 / 一页先看清单四件套出。
源于 2026-12-22 一次真实初步设计校审（重大14 / 一般18 / 建议8）的流程沉淀。

## 其他智能体怎么调用

1. 读 `SKILL.md`——触发条件、工作流、质量门、边界都在里面，照做即可。
2. 按 `references/checklist.md` 逐项查，按 `templates/issue-template.md` 写条目，
   按 `references/output-spec.md` 组四件套。
3. 机械活交给 `scripts/`，判断活（矛盾定性、分级、规范版本）由智能体+联网核查完成。

## 依赖

```bash
pip install pymupdf python-docx pillow lxml
```

## CLI 用法

```bash
# 1 提取文本 + 渲染页面
python3 scripts/extract.py --pdf 图纸.pdf --docx 说明.docx --out work/
# 关键页高清复渲
python3 scripts/extract.py --pdf 图纸.pdf --out work/ --dpi 300 --pages 5,16,27

# 2 三方对照线索（参数多值标出，结论回原页核对）
python3 scripts/cross_check.py --text work/说明.txt work/图纸.txt --out work/cross.json

# 3 工程量量级校验（输入格式见 templates/quantities.example.json）
python3 scripts/quantity_check.py --input quantities.json --out work/qty.json

# 4 规范引用抽取（判定须联网，脚本不判定）
python3 scripts/standards_check.py --text work/说明.txt --out work/standards.json

# 5 配图裁剪红框
python3 scripts/crop_annotate.py --image work/pages/图纸-p016.png \
  --box 0.175,0.128,0.435,0.152 --label M-02 --out work/figs/M-02.png

# 6 图纸标注版 PDF（输入见 templates/annotations.example.json）
python3 scripts/pdf_annotate.py --pdf 图纸.pdf --annotations annotations.json --out 图纸标注版.pdf

# 7 报告批注版 Word（输入见 templates/comments.example.json；不改设计数字）
python3 scripts/word_comment.py --docx 说明.docx --comments comments.json --out 报告批注版.docx
```

每个脚本 `--help` 有完整参数说明。坐标一律归一化 (x0,y0,x1,y1)。

## 将来接 MCP 的接口设想

把脚本层包成 MCP server，工具与脚本一一对应，智能体传路径/JSON 拿结果：

| MCP tool | 输入 | 输出 |
|---|---|---|
| `review_extract` | pdf/docx 路径, dpi, pages | 文本路径、渲染图路径、manifest |
| `review_cross_check` | 文本路径[] | 参数多值清单 JSON |
| `review_quantity_check` | quantities JSON | PASS/FLAG 逐项结果 |
| `review_standards_list` | 文本路径[] | 规范引用清单（待联网判定） |
| `review_crop_annotate` | 图片, 归一化框, 编号 | 配图 PNG |
| `review_pdf_annotate` | 图纸 PDF, annotations JSON | 标注版 PDF |
| `review_word_comment` | 说明 docx, comments JSON | 批注版 docx |

判断层（分级、定性、规范版本判定、意见撰写）不进 MCP，留在调用方智能体，
以保证每条结论都有证据链和复核人。MCP 只做确定性机械操作。

## 边界

- 本 skill 是校审助手不是校审人，报告须留复核人栏，经工程师复核签字才有效。
- 规范原文不收录，条文现查现引；核不到明说，不编条文号。
- 原始文件永不改动，标注/批注均为副本；Word 修订只改无歧义文字错误，不改设计数字。
