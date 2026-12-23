#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DXF 图纸文字提取：图层清单 + 文字标注 + 块名统计，供校审三方对照用线索。

用法:
  python3 dwg_extract.py 图纸.dxf [--out 输出目录]     # 默认输出到当前目录
  python3 dwg_extract.py --check                       # 只检查 ezdxf 是否可用
输出（--out 目录下）:
  dwg-text.md    人读版：文件信息、图层清单、块名统计、实体统计、文字标注表
  dwg-text.json  机读版：同上结构化（layers / blocks / entity_counts / texts）
依赖（可选，不进 requirements 必选）: ezdxf —— pip install ezdxf
  没装时打印安装指引并以退出码 3 结束，不影响 PDF/Word 主流程。

.dwg 说明: ezdxf 不能直读 .dwg 二进制格式。输入 .dwg 时本脚本不硬解析，
打印转 DXF 指引并以退出码 4 结束（优雅降级）:
  - ODA File Converter（免费，https://www.opendesign.com/guestfiles/oda_file_converter）
    批量把 .dwg 转 .dxf（选 ASCII DXF，版本选 R2010/R2013 兼容性较好）
  - LibreDWG 的 dwg2dxf 命令（开源，https://www.gnu.org/software/libredwg/）
  - AutoCAD/中望/浩辰等 CAD 软件打开后「另存为」DXF
转好后对 .dxf 重跑本脚本即可。文字提取只是线索：坐标/图层帮定位，
关键数字（桥长/高程/桩号）仍须回图面（PDF 渲染图或 CAD）目视复核，
注意文字可能是旧标注残留、块内文字未随参数更新。
"""
import argparse, json, os, re, sys
from collections import Counter

INSTALL = ("未检测到 ezdxf，无法提取 DXF 文字（不影响 PDF/Word 主流程）。\n"
           "安装（可选依赖，装一次）:\n"
           "  pip install ezdxf\n"
           "装好后重跑: python3 scripts/dwg_extract.py 图纸.dxf --out 校审输出")

DWG_GUIDE = ("输入是 .dwg：ezdxf 不能直读 .dwg 二进制格式，请先转成 DXF 再跑本脚本。\n"
             "转换途径（任选其一）:\n"
             "  1. ODA File Converter（免费）: https://www.opendesign.com/guestfiles/oda_file_converter\n"
             "     批量转换，输出选 ASCII DXF，版本选 R2010/R2013 兼容性较好\n"
             "  2. LibreDWG（开源）: dwg2dxf 图纸.dwg  （https://www.gnu.org/software/libredwg/）\n"
             "  3. AutoCAD/中望/浩辰等 CAD 软件打开后「另存为」DXF\n"
             "转好后: python3 scripts/dwg_extract.py 图纸.dxf --out 校审输出\n"
             "（若暂时转不了，图纸 PDF 渲染图目视校审不受影响，只是少了 DXF 文字线索。）")

# $INSUNITS 代码 -> 单位名（常用子集，未知代码原样报数字）
INSUNITS = {0: "无单位", 1: "英寸", 2: "英尺", 4: "毫米", 5: "厘米",
            6: "米", 7: "千米", 10: "码"}


def is_dwg_binary(path):
    """按文件头判 .dwg 二进制（AC10xx/AC1.xxx），防扩展名写错误判。"""
    try:
        with open(path, "rb") as f:
            head = f.read(64)
    except OSError:
        return False
    return bool(re.match(rb"AC10\d\d|AC1\.\d", head))


def clean_mtext(raw):
    """MTEXT 兜底清洗：去格式码（ezdxf plain_text 不可用时）。"""
    s = re.sub(r"\\[A-Za-z][^;\\]*;", "", raw or "")
    s = s.replace("\\P", "\n").replace("{", "").replace("}", "")
    return s.strip()


def entity_text(e):
    t = e.dxftype()
    if t == "TEXT":
        return (e.dxf.text or "").strip()
    if t == "MTEXT":
        try:
            return e.plain_text().strip()
        except Exception:
            return clean_mtext(e.text)
    if t == "ATTRIB":
        return (e.dxf.text or "").strip()
    return ""


def extract(path):
    """读 DXF，返回结构化 dict。ezdxf 须已可导入（调用方先查）。"""
    import ezdxf
    recovered = False
    try:
        doc = ezdxf.readfile(path)
    except Exception:
        # 结构有小毛病的 DXF 试恢复读，实在不行把原异常抛给调用方报清楚
        from ezdxf import recover
        doc, auditor = recover.readfile(path)
        recovered = True
        if auditor.has_errors:
            print(f"提示: DXF 结构有 {len(auditor.errors)} 处错误，已用恢复模式读入，"
                  "提取结果可能不全，关键数字请回图面复核。", file=sys.stderr)

    # 图层清单 + 各图层实体数（模型空间 + 图纸空间布局）
    layer_entities = Counter()
    entity_counts = Counter()
    texts, block_inserts = [], Counter()
    layouts = list(doc.layouts)
    for layout in layouts:
        space = "模型空间" if layout.name.lower() == "model" else f"布局:{layout.name}"
        for e in layout:
            et = e.dxftype()
            entity_counts[et] += 1
            layer_entities[e.dxf.layer] += 1
            if et in ("TEXT", "MTEXT"):
                ins = e.dxf.insert
                texts.append({
                    "type": et, "text": entity_text(e), "layer": e.dxf.layer,
                    "space": space,
                    "x": round(float(ins.x), 3), "y": round(float(ins.y), 3),
                    "height": round(float(getattr(e.dxf, "height",
                                                  getattr(e.dxf, "char_height", 0)) or 0), 3),
                })
            elif et == "INSERT":
                block_inserts[e.dxf.name] += 1
                # 图框/标题栏常是块属性，单列 ATTRIB 类型，方便查图号/阶段/比例
                for att in e.attribs:
                    val = entity_text(att)
                    if not val:
                        continue
                    ins = att.dxf.insert
                    texts.append({
                        "type": "ATTRIB", "text": val, "layer": att.dxf.layer,
                        "space": space, "block": e.dxf.name,
                        "tag": getattr(att.dxf, "tag", ""),
                        "x": round(float(ins.x), 3), "y": round(float(ins.y), 3),
                        "height": round(float(getattr(att.dxf, "height", 0) or 0), 3),
                    })
    texts = [t for t in texts if t["text"]]

    layers = []
    for lay in doc.layers:
        layers.append({
            "name": lay.dxf.name,
            "color": lay.dxf.color,
            "linetype": lay.dxf.linetype,
            "on": bool(lay.is_on()),
            "frozen": bool(lay.is_frozen()),
            "locked": bool(lay.is_locked()),
            "entities": layer_entities.get(lay.dxf.name, 0),
        })
    # 实体引用了但图层表里没有的图层（坏文件）也列出来，别悄悄丢
    known = {l["name"] for l in layers}
    for name, n in sorted(layer_entities.items()):
        if name not in known:
            layers.append({"name": name, "color": None, "linetype": None,
                           "on": None, "frozen": None, "locked": None,
                           "entities": n, "note": "图层表中无此层（文件异常）"})

    # 块定义（排除 *Model_Space 等匿名/布局块）与插入统计
    block_defs = sorted(b.name for b in doc.blocks
                        if not b.name.startswith("*"))
    insunits = doc.header.get("$INSUNITS", 0)
    return {
        "file": os.path.abspath(path),
        "dxf_version": doc.dxfversion,
        "acad_release": doc.acad_release,
        "insunits": insunits,
        "units": INSUNITS.get(insunits, f"代码{insunits}"),
        "recovered": recovered,
        "layers": layers,
        "blocks": {"definitions": block_defs,
                   "inserts": dict(sorted(block_inserts.items(),
                                          key=lambda kv: -kv[1]))},
        "entity_counts": dict(sorted(entity_counts.items(), key=lambda kv: -kv[1])),
        "texts": texts,
    }


def to_markdown(d):
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", "<br>")
    lines = [
        "# DXF 文字提取（dwg_extract）",
        "",
        f"- 文件: `{os.path.basename(d['file'])}`",
        f"- DXF 版本: {d['dxf_version']}（{d['acad_release']}），图形单位: {d['units']}"
        + ("，恢复模式读入（结构有错，结果可能不全）" if d["recovered"] else ""),
        f"- 图层 {len(d['layers'])} 个，块定义 {len(d['blocks']['definitions'])} 个，"
        f"文字标注 {len(d['texts'])} 条（TEXT/MTEXT/块属性 ATTRIB）",
        "- 注意: 提取文字只是校审线索，关键数字须回图面目视复核；"
        "旧标注残留、块内文字未更新都可能与图面实际不符。"
        "块定义内的固定文字不展开提取（只取模型/布局空间 TEXT/MTEXT 与块属性 ATTRIB）。",
        "",
        "## 图层清单",
        "",
        "| 图层 | 颜色 | 线型 | 状态 | 实体数 |",
        "|---|---|---|---|---|",
    ]
    for l in d["layers"]:
        state = "—" if l["on"] is None else (
            ("开" if l["on"] else "关") + ("·冻结" if l["frozen"] else "")
            + ("·锁定" if l["locked"] else ""))
        lines.append(f"| {esc(l['name'])} | {l['color'] if l['color'] is not None else '—'} "
                     f"| {esc(l['linetype'] or '—')} | {state} | {l['entities']} |"
                     + (f" {l['note']}" if l.get("note") else ""))
    lines += ["", "## 块名统计（INSERT 插入次数）", ""]
    if d["blocks"]["inserts"]:
        lines += ["| 块名 | 插入次数 |", "|---|---|"]
        lines += [f"| {esc(k)} | {v} |" for k, v in d["blocks"]["inserts"].items()]
    else:
        lines.append("（无块插入）")
    lines += ["", f"块定义共 {len(d['blocks']['definitions'])} 个: "
              + ("、".join(d["blocks"]["definitions"]) or "无"),
              "", "## 实体统计", "",
              "、".join(f"{k} {v}" for k, v in d["entity_counts"].items()) or "（空图）",
              "", "## 文字标注", "",
              "| # | 类型 | 图层 | 空间 | 坐标 (x, y) | 内容 |",
              "|---|---|---|---|---|---|"]
    for i, t in enumerate(d["texts"], 1):
        extra = f"（块 {t['block']} 属性 {t['tag']}）" if t["type"] == "ATTRIB" else ""
        lines.append(f"| {i} | {t['type']} | {esc(t['layer'])} | {esc(t['space'])} "
                     f"| ({t['x']}, {t['y']}) | {esc(t['text'])}{esc(extra)} |")
    if not d["texts"]:
        lines.append("| — | — | — | — | — | （未提取到文字：可能文字全在块定义内/已转曲线/图为空） |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(
        description="DXF 图纸提取：图层清单 + 文字标注(TEXT/MTEXT/块属性) + 块名统计 -> dwg-text.md/.json。"
                    ".dwg 不能直读，会打印转 DXF 指引并以退出码 4 结束；未装 ezdxf 退出码 3。",
        epilog="例: python3 scripts/dwg_extract.py 图纸.dxf --out 校审输出")
    ap.add_argument("input", nargs="?", help="输入 .dxf 文件（.dwg 会给出转 DXF 指引）")
    ap.add_argument("--out", default=".", help="输出目录，默认当前目录；生成 dwg-text.md 与 dwg-text.json")
    ap.add_argument("--check", action="store_true", help="只检查 ezdxf 是否可用")
    a = ap.parse_args()

    if a.check:
        try:
            import ezdxf
            print(f"ezdxf 可用: {ezdxf.__version__}")
        except ImportError:
            print(INSTALL); sys.exit(3)
        return
    if not a.input:
        ap.error("请给输入文件，或用 --check 检查 ezdxf")
    if not os.path.isfile(a.input):
        print(f"文件不存在: {a.input}", file=sys.stderr); sys.exit(2)

    # .dwg 降级先于 ezdxf 检查：没装 ezdxf 也能拿到转换指引。
    # 例外：扩展名 .dwg 但内容实为 DXF 文本（另存时改错名）则照常提取并提示。
    ext = os.path.splitext(a.input)[1].lower()
    if is_dwg_binary(a.input) or ext == ".dwg":
        head = open(a.input, "rb").read(4096)
        if ext == ".dwg" and b"SECTION" in head and not is_dwg_binary(a.input):
            print("提示: 扩展名是 .dwg 但内容为 DXF 文本，按 DXF 提取。", file=sys.stderr)
        else:
            print(DWG_GUIDE, file=sys.stderr); sys.exit(4)
    if ext not in (".dxf", ".dwg", ""):  # .dwg 到这里只剩内容实为 DXF 的情况
        print(f"只支持 .dxf 输入（收到 {a.input}）；.dwg 请先转 DXF，"
              "PDF 图纸走 scripts/extract.py。", file=sys.stderr); sys.exit(2)

    try:
        import ezdxf  # noqa: F401
    except ImportError:
        print(INSTALL, file=sys.stderr); sys.exit(3)

    try:
        data = extract(a.input)
    except Exception as e:
        print(f"DXF 读取失败: {e}\n文件可能损坏或不是 DXF；"
              "可试 CAD 软件重新另存为 DXF（R2010/R2013）再跑。", file=sys.stderr)
        sys.exit(5)

    os.makedirs(a.out, exist_ok=True)
    md = os.path.join(a.out, "dwg-text.md")
    js = os.path.join(a.out, "dwg-text.json")
    open(md, "w", encoding="utf-8").write(to_markdown(data))
    json.dump(data, open(js, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"图层 {len(data['layers'])} 个，块插入 {sum(data['blocks']['inserts'].values())} 处"
          f"（{len(data['blocks']['inserts'])} 种），文字标注 {len(data['texts'])} 条")
    print("输出:", md)
    print("输出:", js)


if __name__ == "__main__":
    main()
