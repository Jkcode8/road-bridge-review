#!/usr/bin/env python3
"""路桥校审 MCP server（stdio，零额外依赖）。

手写 JSON-RPC 2.0 over stdio（换行分隔），遵循 MCP 的
initialize / notifications/initialized / ping / tools/list / tools/call。

设计原则：
- 判断层不进 MCP：这里只把 scripts/ 下的机械活脚本包成工具，
  分级、定性、写意见仍由智能体按 SKILL.md 做。
- 工具参数与脚本 CLI 一一对应，调用一律 subprocess + 参数数组（无 shell）。
- 路径安全：只接受本地文件路径（拒绝 URL、NUL）；输入须存在；
  输出不得覆盖输入，不得写进 skill 的 scripts/references/templates/mcp 目录。
- 返回文件路径与 stdout/stderr 摘要，不回传大文件内容。

启动：python3 mcp/server.py   （由 MCP 客户端以 stdio 拉起，勿在终端裸跑等输入）
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_ROOT / "scripts"
SERVER_NAME = "road-bridge-review"
SERVER_VERSION = "5.0.0"
DEFAULT_PROTOCOL = "2024-11-05"
MAX_OUTPUT_CHARS = 20000
DEFAULT_TIMEOUT = 600
MAX_TIMEOUT = 1800

# ---------------------------------------------------------------- 工具定义
# kind: file=已存在文件 / files=文件数组 / out_file / out_dir / str / int / num / bool / box
TOOLS = [
    {
        "name": "review",
        "script": "review.py",
        "description": "一键机械活：提取说明+图纸文本/渲染图、三方对照线索、规范引用抽取，生成 brief.md 简报。结论判断由智能体读简报后按 SKILL.md 做。",
        "params": [
            ("report", "file", True, "设计说明 .docx 路径"),
            ("drawings", "file", True, "图纸 PDF 路径（含工程量表）"),
            ("out", "out_dir", True, "输出目录（不存在自动建），内含 brief.md"),
            ("dpi", "int", False, "图纸渲染分辨率，默认 180"),
        ],
    },
    {
        "name": "extract",
        "script": "extract.py",
        "description": "提取 PDF/DOCX 文本并渲染页面图（pdf 与 docx 至少给一个，均可多文件）。",
        "params": [
            ("pdf", "files", False, "图纸 PDF 路径数组"),
            ("docx", "files", False, "说明 docx 路径数组"),
            ("out", "out_dir", True, "输出目录"),
            ("dpi", "int", False, "渲染分辨率，默认 180，关键页 300"),
            ("pages", "str", False, "只渲染这些页，逗号分隔，如 5,16,27"),
            ("no_ocr", "bool", False, "扫描页不做 OCR 兜底"),
        ],
    },
    {
        "name": "cross_check",
        "script": "cross_check.py",
        "description": "从提取文本中抽关键参数候选值，标出跨文件不一致（线索，非结论）。",
        "params": [
            ("text", "files", True, "extract 产出的文本文件路径数组"),
            ("out", "out_file", False, "输出 JSON 路径"),
        ],
    },
    {
        "name": "quantity_check",
        "script": "quantity_check.py",
        "description": "工程量量级校验（面积/体积/计数/求和/比例等，输入格式见 templates/quantities.example.json）。",
        "params": [
            ("input", "file", True, "quantities.json 路径"),
            ("out", "out_file", False, "输出 JSON 路径"),
        ],
    },
    {
        "name": "standards_check",
        "script": "standards_check.py",
        "description": "抽取规范引用并查本地规范库判定现行/废止/版本不符；「需联网核实」项由智能体再联网查。",
        "params": [
            ("text", "files", True, "extract 产出的文本文件路径数组"),
            ("known", "file", False, "联网核实结论 JSON（编号->status/current/source），覆盖本地判定"),
            ("db", "file", False, "规范库路径，默认 references/standards-db.json"),
            ("out", "out_file", False, "输出 JSON 路径"),
        ],
    },
    {
        "name": "param_table",
        "script": "param_table.py",
        "reserved": True,
        "description": "参数对照表生成：params.json → param-table.md/json，矛盾标红。",
        "params": [
            ("input", "file", False, "预留：参数表输入 JSON 路径"),
            ("out", "out_file", False, "预留：输出文件路径"),
        ],
    },
    {
        "name": "calc_check",
        "script": "calc_check.py",
        "reserved": True,
        "description": "计算量级复核：calc.json → PASS/FLAG 清单（经验量级，非规范限值）。",
        "params": [
            ("input", "file", False, "预留：计算复核输入 JSON 路径"),
            ("out", "out_file", False, "预留：输出文件路径"),
        ],
    },
    {
        "name": "crop_annotate",
        "script": "crop_annotate.py",
        "description": "裁剪渲染页问题区域并加红框编号，产出配图 PNG。",
        "params": [
            ("image", "file", True, "渲染页 PNG 路径"),
            ("box", "box", True, "归一化框：\"x0,y0,x1,y1\" 字符串或 [x0,y0,x1,y1] 数组，取值 0~1"),
            ("label", "str", True, "编号标签，如 M-02"),
            ("out", "out_file", True, "输出 PNG 路径"),
            ("pad", "num", False, "裁剪留白（框宽/高的倍数），默认 0.6"),
        ],
    },
    {
        "name": "pdf_annotate",
        "script": "pdf_annotate.py",
        "description": "生成图纸标注版 PDF（原图红框批注+编号，末尾标注索引页；原文件只读）。",
        "params": [
            ("pdf", "file", True, "原图纸 PDF 路径"),
            ("annotations", "file", True, "annotations.json 路径（格式见 templates/annotations.example.json）"),
            ("out", "out_file", True, "输出 PDF 路径"),
        ],
    },
    {
        "name": "word_comment",
        "script": "word_comment.py",
        "description": "给说明 docx 副本加校审批注（不改设计数字）。",
        "params": [
            ("docx", "file", True, "原说明 docx 路径"),
            ("comments", "file", True, "comments.json 路径（格式见 templates/comments.example.json）"),
            ("out", "out_file", True, "输出批注版 docx 路径"),
            ("author", "str", False, "批注作者"),
            ("date", "str", False, "批注日期 ISO 格式"),
        ],
    },
    {
        "name": "word_revise",
        "script": "word_revise.py",
        "description": "Word 修订模式：仅无歧义文字错误以 track changes 改在副本上（设计数字/参数/结论绝不修订）。",
        "params": [
            ("docx", "file", True, "原说明 docx 路径（只读）"),
            ("revisions", "file", True, "revisions.json 路径（格式见 templates/revisions.example.json）"),
            ("out", "out_file", True, "输出修订版 docx 路径"),
        ],
    },
    {
        "name": "assemble",
        "script": "assemble.py",
        "description": "issues.json 自动组装配图版校审意见 Word + 一页先看清单（条目格式见 templates/issues.example.json）。",
        "params": [
            ("issues", "file", True, "问题条目 JSON 路径"),
            ("project", "str", False, "项目名（缺省取 issues.json 的 project）"),
            ("date", "str", False, "审查日期（缺省取 issues.json 的 date）"),
            ("out", "out_dir", True, "输出目录（不存在自动建）"),
        ],
    },
]
TOOL_MAP = {t["name"]: t for t in TOOLS}

_JSON_TYPE = {"file": "string", "files": "array", "out_file": "string",
              "out_dir": "string", "str": "string", "int": "integer",
              "num": "number", "bool": "boolean", "box": ["string", "array"]}


def tool_schema(tool):
    props, required = {}, []
    for name, kind, req, desc in tool["params"]:
        p = {"type": _JSON_TYPE[kind], "description": desc}
        if kind == "files":
            p["items"] = {"type": "string"}
        if kind == "box":
            p["items"] = {"type": "number"}
        props[name] = p
        if req:
            required.append(name)
    props["timeout_seconds"] = {
        "type": "integer",
        "description": f"脚本超时秒数，默认 {DEFAULT_TIMEOUT}，上限 {MAX_TIMEOUT}",
    }
    return {"type": "object", "properties": props, "required": required,
            "additionalProperties": False}


# ---------------------------------------------------------------- 路径安全
class ToolError(Exception):
    pass


def _resolve_local(value, what):
    if not isinstance(value, str) or not value.strip():
        raise ToolError(f"{what} 须为非空本地路径字符串")
    if "\x00" in value or "://" in value:
        raise ToolError(f"{what} 只允许本地文件路径，拒绝 URL/非法字符: {value!r}")
    return Path(os.path.expanduser(value)).resolve()


def _input_file(value, what):
    p = _resolve_local(value, what)
    if not p.is_file():
        raise ToolError(f"{what} 不存在或不是文件: {p}")
    return p


_PROTECTED = [SKILL_ROOT / d for d in ("scripts", "references", "templates", "mcp")]


def _output_path(value, what, inputs):
    p = _resolve_local(value, what)
    if p in inputs:
        raise ToolError(f"{what} 不得覆盖输入文件: {p}")
    for d in _PROTECTED:
        if p == d or d in p.parents:
            raise ToolError(f"{what} 不得写入 skill 内部目录 {d}: {p}")
    return p


def _describe_output(p):
    if p.is_dir():
        files = sorted(str(f) for f in p.rglob("*") if f.is_file())
        return {"path": str(p), "type": "dir", "file_count": len(files),
                "files": files[:100]}
    if p.is_file():
        return {"path": str(p), "type": "file", "size_bytes": p.stat().st_size}
    return {"path": str(p), "type": "missing"}


# ---------------------------------------------------------------- 工具调用
def call_tool(name, args):
    tool = TOOL_MAP.get(name)
    if tool is None:
        raise ToolError(f"未知工具: {name}（可用: {', '.join(TOOL_MAP)}）")
    if not isinstance(args, dict):
        raise ToolError("arguments 须为对象")
    allowed = {p[0] for p in tool["params"]} | {"timeout_seconds"}
    unknown = set(args) - allowed
    if unknown:
        raise ToolError(f"未知参数: {sorted(unknown)}")
    for pname, _k, req, _d in tool["params"]:
        if req and args.get(pname) in (None, "", []):
            raise ToolError(f"缺少必填参数: {pname}")

    script = SCRIPTS / tool["script"]
    if not script.is_file():
        # 预留工具（param_table / calc_check）脚本未就位时的明确回话
        raise ToolError(
            f"工具 {name} 为预留接口：scripts/{tool['script']} 尚不存在，"
            "脚本就位后本 server 会按 --input/--out 约定自动转发；"
            "在此之前请按 SKILL.md 手工完成该步，不要假装已核。")

    timeout = args.get("timeout_seconds", DEFAULT_TIMEOUT)
    if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0:
        raise ToolError("timeout_seconds 须为正整数")
    timeout = min(timeout, MAX_TIMEOUT)

    cli, inputs, outputs = [], [], []
    for pname, kind, _req, _d in tool["params"]:
        if pname not in args or args[pname] is None:
            continue
        v, flag = args[pname], "--" + pname.replace("_", "-")
        if kind == "file":
            p = _input_file(v, pname)
            inputs.append(p)
            cli += [flag, str(p)]
        elif kind == "files":
            if not isinstance(v, list) or not v:
                raise ToolError(f"{pname} 须为非空路径数组")
            ps = [_input_file(x, pname) for x in v]
            inputs += ps
            cli += [flag] + [str(p) for p in ps]
        elif kind in ("out_file", "out_dir"):
            p = _output_path(v, pname, inputs)
            outputs.append(p)
            if kind == "out_file":
                p.parent.mkdir(parents=True, exist_ok=True)
            cli += [flag, str(p)]
        elif kind == "bool":
            if not isinstance(v, bool):
                raise ToolError(f"{pname} 须为布尔值")
            if v:
                cli.append(flag)
        elif kind == "int":
            if not isinstance(v, int) or isinstance(v, bool):
                raise ToolError(f"{pname} 须为整数")
            cli += [flag, str(v)]
        elif kind == "num":
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise ToolError(f"{pname} 须为数字")
            cli += [flag, str(v)]
        elif kind == "box":
            if isinstance(v, list):
                if len(v) != 4 or not all(isinstance(x, (int, float)) for x in v):
                    raise ToolError("box 数组须为 4 个数字 [x0,y0,x1,y1]")
                v = ",".join(str(x) for x in v)
            if not isinstance(v, str):
                raise ToolError('box 须为 "x0,y0,x1,y1" 字符串或 4 元数组')
            parts = v.split(",")
            try:
                nums = [float(x) for x in parts]
            except ValueError:
                raise ToolError(f"box 无法解析: {v!r}")
            if len(nums) != 4 or not all(0 <= x <= 1 for x in nums):
                raise ToolError(f"box 须为 4 个 0~1 归一化坐标: {v!r}")
            cli += [flag, v]
        else:  # str
            if not isinstance(v, str):
                raise ToolError(f"{pname} 须为字符串")
            cli += [flag, v]

    if name == "extract" and not (args.get("pdf") or args.get("docx")):
        raise ToolError("extract 至少给 pdf 或 docx 之一")

    cmd = [sys.executable, str(script)] + cli
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout, cwd=str(SKILL_ROOT))
    except subprocess.TimeoutExpired:
        raise ToolError(f"脚本超时（{timeout}s）: {tool['script']}")

    def clip(s):
        s = s or ""
        return s if len(s) <= MAX_OUTPUT_CHARS else (
            s[:MAX_OUTPUT_CHARS] + f"\n…[截断，共 {len(s)} 字符]")

    summary = {
        "tool": name,
        "script": f"scripts/{tool['script']}",
        "exit_code": proc.returncode,
        "outputs": [_describe_output(p) for p in outputs],
        "stdout": clip(proc.stdout),
        "stderr": clip(proc.stderr),
    }
    return summary, proc.returncode != 0


# ---------------------------------------------------------------- JSON-RPC
def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    params = msg.get("params") or {}
    if mid is None:  # notification，如 notifications/initialized
        return
    try:
        if method == "initialize":
            result = {
                "protocolVersion": params.get("protocolVersion", DEFAULT_PROTOCOL),
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": "只做机械活（提取/对照线索/规范库判定/标注/组装），"
                                "判断层（分级、定性、写意见）仍由智能体按 SKILL.md 做；"
                                "脚本输出是线索，结论须回原页核对。",
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [
                {"name": t["name"], "description": t["description"],
                 "inputSchema": tool_schema(t)} for t in TOOLS]}
        elif method == "tools/call":
            try:
                summary, is_error = call_tool(params.get("name"),
                                              params.get("arguments") or {})
                text = json.dumps(summary, ensure_ascii=False, indent=2)
            except ToolError as e:
                is_error, text = True, str(e)
            result = {"content": [{"type": "text", "text": text}],
                      "isError": is_error}
        elif method in ("resources/list", "prompts/list"):
            result = {method.split("/")[0]: []}
        else:
            send({"jsonrpc": "2.0", "id": mid,
                  "error": {"code": -32601, "message": f"method not found: {method}"}})
            return
        send({"jsonrpc": "2.0", "id": mid, "result": result})
    except Exception as e:  # 不让单条坏消息打死 server
        send({"jsonrpc": "2.0", "id": mid,
              "error": {"code": -32603, "message": f"internal error: {e}"}})


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            send({"jsonrpc": "2.0", "id": None,
                  "error": {"code": -32700, "message": "parse error"}})
            continue
        handle(msg)


if __name__ == "__main__":
    main()
