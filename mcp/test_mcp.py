#!/usr/bin/env python3
"""MCP server 可复现验证：initialize + tools/list + tools/call。

用法: python3 mcp/test_mcp.py
做四件事并断言：
1. initialize 握手拿到 serverInfo / protocolVersion；
2. tools/list 列出全部 12 个工具（含预留的 param_table / calc_check）；
3. tools/call quantity_check 用 templates/quantities.example.json 实跑，
   断言 exit_code=0 且输出 JSON 文件真实生成；
4. tools/call param_table（脚本未就位时）应返回 isError 且说明是预留接口
   （脚本已就位则跳过此断言）。
全部通过打印 PASS 并以 0 退出。
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_ROOT = HERE.parent
EXPECTED = ["review", "extract", "cross_check", "quantity_check",
            "standards_check", "param_table", "calc_check", "crop_annotate",
            "pdf_annotate", "word_comment", "word_revise", "assemble"]


def main():
    proc = subprocess.Popen(
        [sys.executable, str(HERE / "server.py")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def rpc(mid, method, params=None):
        proc.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "id": mid, "method": method,
             "params": params or {}}) + "\n")
        proc.stdin.flush()
        return json.loads(proc.stdout.readline())

    try:
        # 1) initialize
        r = rpc(1, "initialize", {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "test_mcp", "version": "0"}})
        info = r["result"]["serverInfo"]
        print(f"[initialize] protocol={r['result']['protocolVersion']} "
              f"server={info['name']} v{info['version']}")
        assert info["name"] == "road-bridge-review"
        proc.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        proc.stdin.flush()

        # 2) tools/list
        r = rpc(2, "tools/list")
        names = [t["name"] for t in r["result"]["tools"]]
        print(f"[tools/list] {len(names)} tools: {', '.join(names)}")
        assert names == EXPECTED, names
        for t in r["result"]["tools"]:
            assert t["inputSchema"]["type"] == "object" and t["description"]

        # 3) tools/call quantity_check（templates 样例实跑）
        with tempfile.TemporaryDirectory() as td:
            out = str(Path(td) / "quantity-result.json")
            r = rpc(3, "tools/call", {"name": "quantity_check", "arguments": {
                "input": str(SKILL_ROOT / "templates" / "quantities.example.json"),
                "out": out}})
            res = r["result"]
            summary = json.loads(res["content"][0]["text"])
            print(f"[tools/call quantity_check] isError={res['isError']} "
                  f"exit_code={summary['exit_code']} outputs={summary['outputs']}")
            print("  stdout 首行:", (summary["stdout"].strip().splitlines()
                                     or [""])[0][:200])
            assert res["isError"] is False and summary["exit_code"] == 0
            assert Path(out).is_file() and Path(out).stat().st_size > 0

        # 4) 预留工具：脚本未就位须明确报错，不假装成功
        if not (SKILL_ROOT / "scripts" / "param_table.py").is_file():
            r = rpc(4, "tools/call", {"name": "param_table", "arguments": {}})
            text = r["result"]["content"][0]["text"]
            print(f"[tools/call param_table] isError={r['result']['isError']} "
                  f"msg={text[:80]}…")
            assert r["result"]["isError"] is True and "预留" in text
        else:
            print("[tools/call param_table] 脚本已就位，跳过预留断言")

        # 5) 路径安全：URL 输入须被拒
        r = rpc(5, "tools/call", {"name": "quantity_check", "arguments": {
            "input": "https://example.com/q.json"}})
        print(f"[path safety] URL 输入 isError={r['result']['isError']}")
        assert r["result"]["isError"] is True

        print("PASS: initialize / tools/list / tools/call 全部通过")
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)


if __name__ == "__main__":
    main()
