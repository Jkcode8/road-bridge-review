#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提取设计说明/图纸：逐页文本 + 逐页渲染图 + manifest.json。

用法:
  python3 extract.py --pdf 图纸.pdf --docx 说明.docx --out work/
  python3 extract.py --pdf 图纸.pdf --out work/ --dpi 300 --pages 5,16,27

依赖: PyMuPDF (pip install pymupdf), python-docx, Pillow。
输出: work/<名>.txt（带页码标记）、work/pages/<名>-pNNN.png、work/manifest.json
"""
import argparse, json, os, sys


def extract_pdf(path, out, dpi, pages, ocr=True):
    import pymupdf
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ocr import ocr_image, available as ocr_available
    doc = pymupdf.open(path)
    name = os.path.splitext(os.path.basename(path))[0]
    pagedir = os.path.join(out, "pages"); os.makedirs(pagedir, exist_ok=True)
    texts, rendered, ocr_pages, scan_pages = [], [], [], []
    for i, page in enumerate(doc, 1):
        body = page.get_text()
        is_scan = len(body.strip()) < 20
        if is_scan:
            scan_pages.append(i)
        if pages is None or i in pages or is_scan:
            pix = page.get_pixmap(dpi=max(dpi, 300) if is_scan else dpi)
            p = os.path.join(pagedir, f"{name}-p{i:03d}.png")
            pix.save(p); rendered.append(p)
            if is_scan and ocr:
                got = ocr_image(p)
                if got and got.strip():
                    body = f"[本页为扫描件，以下为 OCR 识别，数字须目视复核]\n{got}"
                    ocr_pages.append(i)
                else:
                    body = "[本页为扫描件且未 OCR（tesseract 不可用或识别为空），须看渲染图目视]"
        texts.append(f"\n===== PDF第{i}页 =====\n" + body)
    txt = os.path.join(out, name + ".txt")
    open(txt, "w", encoding="utf-8").write("".join(texts))
    if scan_pages:
        print(f"扫描页（无文字层）: {scan_pages}；OCR 成功: {ocr_pages or '无'}"
              + ("" if ocr_available() else "；tesseract 未装，见 scripts/ocr.py --check 安装指引"))
    return {"file": path, "kind": "pdf", "pages": len(doc), "text": txt, "rendered": rendered,
            "scan_pages": scan_pages, "ocr_pages": ocr_pages}


def extract_docx(path, out):
    from docx import Document
    d = Document(path)
    name = os.path.splitext(os.path.basename(path))[0]
    lines = [p.text for p in d.paragraphs]
    for ti, t in enumerate(d.tables, 1):
        lines.append(f"\n--- 表{ti} ---")
        for row in t.rows:
            lines.append(" | ".join(c.text.strip() for c in row.cells))
    txt = os.path.join(out, name + ".txt")
    open(txt, "w", encoding="utf-8").write("\n".join(lines))
    return {"file": path, "kind": "docx", "paragraphs": len(d.paragraphs),
            "tables": len(d.tables), "text": txt}


def main():
    ap = argparse.ArgumentParser(description="提取说明/图纸文本并渲染页面图")
    ap.add_argument("--pdf", action="append", default=[], help="图纸 PDF（可多次）")
    ap.add_argument("--docx", action="append", default=[], help="说明 docx（可多次）")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--dpi", type=int, default=180, help="渲染分辨率，默认180，关键页300")
    ap.add_argument("--pages", default=None, help="只渲染这些页，逗号分隔，如 5,16,27")
    ap.add_argument("--no-ocr", action="store_true", help="扫描页不做 OCR 兜底")
    a = ap.parse_args()
    if not a.pdf and not a.docx:
        ap.error("至少给一个 --pdf 或 --docx")
    os.makedirs(a.out, exist_ok=True)
    pages = {int(x) for x in a.pages.split(",")} if a.pages else None
    manifest = [extract_pdf(p, a.out, a.dpi, pages, ocr=not a.no_ocr) for p in a.pdf]
    manifest += [extract_docx(p, a.out) for p in a.docx]
    mp = os.path.join(a.out, "manifest.json")
    json.dump(manifest, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    for m in manifest:
        print(m["kind"], m["file"], "->", m["text"],
              f"({m.get('pages', m.get('paragraphs'))} 页/段, 渲染 {len(m.get('rendered', []))} 页)")
    print("manifest:", mp)


if __name__ == "__main__":
    main()
