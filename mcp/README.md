# 路桥校审 MCP 接入（v5）

把 `scripts/` 的机械活包成 MCP 工具，任何支持 MCP（stdio）的智能体都能调，
不用再拼命令行。server 是零额外依赖的手写 JSON-RPC（`server.py`，Python 3.10+），
不需要装官方 `mcp` 包；脚本本身的依赖照旧先装一次：

```bash
cd road-bridge-review
pip install -r requirements.txt
```

> **判断层仍由智能体按 `SKILL.md` 做**——MCP 工具只做提取、对照线索、规范库判定、
> 标注、组装等机械活并返回文件路径/摘要；分级、定性、写意见、回原页核对不在工具里。

下面示例中的路径换成你机器上 skill 的实际绝对路径。

## Claude Code

项目根目录放 `.mcp.json`：

```json
{
  "mcpServers": {
    "road-bridge-review": {
      "command": "python3",
      "args": ["/path/to/road-bridge-review/mcp/server.py"]
    }
  }
}
```

或一条命令添加：

```bash
claude mcp add road-bridge-review -- python3 /path/to/road-bridge-review/mcp/server.py
```

## Codex

`~/.codex/config.toml`（或项目 `.codex/config.toml`）加：

```toml
[mcp_servers.road-bridge-review]
command = "python3"
args = ["/path/to/road-bridge-review/mcp/server.py"]
```

## 通用 stdio 配置

任何 MCP 客户端的 stdio 方式都是同一件事：以子进程拉起
`python3 /path/to/road-bridge-review/mcp/server.py`，stdin/stdout 走
换行分隔的 JSON-RPC 2.0（MCP `initialize` → `tools/list` → `tools/call`）。
Windows 上把 `python3` 换成 `python`，路径用双反斜杠或正斜杠均可。

## 工具清单

| 工具 | 对应脚本 | 用途 |
|---|---|---|
| `review` | `scripts/review.py` | 一键提取+对照线索+规范抽取，生成 brief.md |
| `extract` | `scripts/extract.py` | 提取 PDF/DOCX 文本、渲染页面图 |
| `cross_check` | `scripts/cross_check.py` | 关键参数跨文件不一致线索 |
| `quantity_check` | `scripts/quantity_check.py` | 工程量量级校验 |
| `standards_check` | `scripts/standards_check.py` | 规范引用抽取+本地库判定 |
| `param_table` | `scripts/param_table.py` | params.json → 对照表 md/json，矛盾标红 |
| `calc_check` | `scripts/calc_check.py` | calc.json → 量级复核 PASS/FLAG |
| `crop_annotate` | `scripts/crop_annotate.py` | 红框裁剪配图 PNG |
| `pdf_annotate` | `scripts/pdf_annotate.py` | 图纸标注版 PDF |
| `word_comment` | `scripts/word_comment.py` | 说明批注版 Word |
| `word_revise` | `scripts/word_revise.py` | 无歧义文字错误修订模式改副本 |
| `assemble` | `scripts/assemble.py` | issues.json 组装配图版 Word + 一页先看清单 |

参数与各脚本 CLI 一一对应（`--help` 可查），外加可选 `timeout_seconds`。
每个工具返回 JSON 摘要：`exit_code`、输出文件路径/大小（目录则列文件）、
stdout/stderr（超长截断）。JSON 输入（issues/comments 等）先由智能体写成文件再传路径。

路径安全：只接受本地文件路径（拒绝 URL）；输入须存在；输出不得覆盖输入，
不得写进 skill 的 `scripts/references/templates/mcp` 目录；调用用参数数组、无 shell。

## 自检

```bash
python3 mcp/test_mcp.py
```

实跑 initialize + tools/list + quantity_check（用 `templates/` 样例），
全过打印 `PASS`。
