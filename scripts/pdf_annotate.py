#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图纸标注版 PDF：在原图纸副本上加红框批注+编号标签，末尾追加标注索引页。

用法:
  python3 pdf_annotate.py --pdf 图纸.pdf --annotations annotations.json --out 图纸标注版.pdf
annotations.json 格式见 templates/annotations.example.json：
  [{"page":16,"code":"M-02","rect":[0.17,0.12,0.44,0.16],"summary":"问题简述","suggestion":"修改建议","label":"a"}]
rect 为归一化坐标；label 位置 a=框上左 ar=框上右 b=框下左 br=框下右 l=左 r=右。
依赖: PyMuPDF。原文件不改动。
"""
import argparse, json
from collections import defaultdict


def main():
    ap = argparse.ArgumentParser(description="生成图纸标注版 PDF")
    ap.add_argument("--pdf", required=True, help="原图纸 PDF")
    ap.add_argument("--annotations", required=True, help="annotations.json")
    ap.add_argument("--out", required=True, help="输出 PDF")
    a = ap.parse_args()
    import pymupdf
    anns = json.load(open(a.annotations, encoding="utf-8"))
    doc = pymupdf.open(a.pdf)
    for an in anns:
        page = doc[an["page"] - 1]; W, H = page.rect.width, page.rect.height
        x0, y0, x1, y1 = an["rect"]
        r = pymupdf.Rect(x0*W, y0*H, x1*W, y1*H)
        annot = page.add_rect_annot(r)
        annot.set_colors(stroke=(0.86, 0, 0)); annot.set_border(width=1.6)
        annot.set_info(title=an["code"], content=f"{an['summary']}\n建议：{an.get('suggestion','')}")
        annot.update()
        code = an["code"]; fs = max(9, W / 110)
        tw = pymupdf.get_text_length(code, fontsize=fs) + 8; th = fs + 6
        lab = an.get("label", "a")
        lx = {"a": r.x0, "b": r.x0, "ar": r.x1-tw, "br": r.x1-tw,
              "l": max(2, r.x0-tw-2), "r": r.x1+2}.get(lab, r.x0)
        ly = {"a": r.y0-th-2, "ar": r.y0-th-2, "b": r.y1+2, "br": r.y1+2,
              "l": r.y0, "r": r.y0}.get(lab, r.y0-th-2)
        lr = pymupdf.Rect(lx, max(2, ly), lx+tw, max(2, ly)+th)
        page.draw_rect(lr, color=(0.86, 0, 0), fill=(0.86, 0, 0))
        page.insert_text((lr.x0+4, lr.y1-4), code, fontsize=fs, color=(1, 1, 1))
    # 索引页
    by_code = defaultdict(list)
    for an in anns: by_code[an["code"]].append(an)
    page = doc.new_page(width=595, height=842)
    y = 48
    page.insert_text((48, y), "图纸标注索引", fontsize=18, fontname="china-s"); y += 30
    for code in sorted(by_code):
        for an in by_code[code]:
            lines = [f"{code}  第{an['page']}页  {an['summary']}", f"    建议：{an.get('suggestion','')}"]
            for ln in lines:
                for i in range(0, len(ln), 42):
                    if y > 800:
                        page = doc.new_page(width=595, height=842); y = 48
                    page.insert_text((48, y), ln[i:i+42], fontsize=10, fontname="china-s"); y += 15
            y += 6
    doc.save(a.out, garbage=3, deflate=True)
    print(f"written: {a.out}  批注 {len(anns)} 条 / {len(by_code)} 个编号, 共 {len(doc)} 页")


if __name__ == "__main__":
    main()
