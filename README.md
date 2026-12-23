# 路桥校审助手（v5）

把设计说明和图纸发给智能体，它帮你查矛盾、查缺项、核规范版本，
交回一套能直接发给设计方的校审意见。

## 3 步上手

**第 1 步：拿到这个 skill**（二选一，见下面「怎么拿到」），放进你的智能体。

**第 2 步：装依赖**（只需一次；Python 3.10 以上，没有先装 [python.org](https://www.python.org/downloads/)）

```bash
cd road-bridge-review
pip install -r requirements.txt
```

**第 3 步：把说明 + 图纸发给智能体，说这一句**（复制改文件名即可）：

> 用路桥校审 skill 审这两份文件：说明.docx 和图纸.pdf。先跑 `python3 scripts/review.py --report 说明.docx --drawings 图纸.pdf --out 校审输出`，再按生成的 brief.md 继续判断，交付四件套。

不想打命令也行：直接把两个文件发给装了 skill 的智能体，说「帮我校审」，它自己会跑。

## 先跑示例验证（装完花 1 分钟，确认装对了）

包里带一套虚构示例工程（故意埋了 8 类矛盾）。在 skill 根目录跑：

```bash
python3 scripts/review.py --report examples/示例说明.docx --drawings examples/示例图纸.pdf --out 示例输出
```

打开 `示例输出/brief.md`，对照 `examples/expected.md` 标准答案：
桥长 48 vs 42、伸缩缝 D60/D40/80型、阶段不一致、废止规范、图号缺 QL-03 等线索都出现 = 装对了。

## 你会拿到什么（四件套）

1. **配图版校审意见 Word**——问题分重大/一般/建议，每条旁边贴着问题截图（红框标出），可直接发设计方。
2. **图纸标注版 PDF**——原图纸上直接红框批注，翻到哪页看哪页的问题。
3. **报告批注版 Word**——在说明原文上加批注，不改设计方的数字。
4. **一页先看清单**——重大问题按处理顺序排好，每条附一句可直接问设计方的话，开会前看这一页就够。

## 怎么拿到

- **GitHub 公开仓库**（推荐）：`git clone https://github.com/Jkcode8/road-bridge-review.git`，更新时 `git pull` 即可。
- **zip 包**：JK 发你 `road-bridge-review-skill-v5.zip`，解压后把整个 `road-bridge-review` 文件夹放进智能体的 skills 目录：
  - Muse：`~/.claude/skills/`
  - Codex：`~/.codex/skills/`
  - Muse：`~/workspace/custom-skills/`（或直接把 zip 发给 Muse 让它装）

## 常见问题

**说明是 .doc 不是 .docx？** 先在 Word 里另存为 .docx。
**没有计算书/地质/水文？** 照常审，缺的资料会在意见里列为「需补」，不会瞎猜。
**跑命令报缺依赖？** 回到第 2 步装依赖；报错信息里也会给出可复制的安装命令。
**结论能直接用吗？** 这是校审助手不是校审人——意见要经工程师复核签字才有效，报告里留了复核人栏。
**规范版本准吗？** 先查内置规范库（常用路桥规范现行版本，注核查日期和来源），库里没有的再联网核；核不到的会明说「未核实」，不会编。
**有 DWG 图纸？** 能读：转 DXF 后用 `scripts/dwg_extract.py` 抽图层和文字标注（需 `pip install ezdxf`，DWG 转换指引脚本会告诉你）。
**施工图能审吗？** 能，内置施工图清单（钢筋图/构造/大样/材料表勾稽）。概算不在范围内，只核数量不核价。
**有计算书？** 关键结果做经验量级复核（支座反力/桩长/配筋率等），异常标出来人工确认，不代替结构计算。
**想让智能体直接调工具？** 包里有 MCP server（`mcp/`），Claude Code/Codex 接入配置见 `mcp/README.md`。
**图纸是扫描件？** 能审：无文字层的页会自动尝试 OCR（需另装 tesseract，`python3 scripts/ocr.py --check` 有安装指引），没装也不卡流程，简报会标明哪些页要目视。
**原始文件会被改吗？** 不会，标注和批注都是副本。

## 给智能体看的

工作流、清单、模板在 `SKILL.md`、`references/`、`templates/`。
一键入口 `scripts/review.py` 把提取、三方对照、规范抽取收敛成一条命令并生成 `brief.md`；
其余脚本（工程量校验、配图标注、PDF 标注、Word 批注）按简报在后半程调用，每个都有 `--help`。
配图版 Word 与先看清单由 `scripts/assemble.py --issues issues.json --out 校审输出` 自动组装（条目格式见 `templates/issues.example.json`）。
