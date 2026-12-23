#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配图裁剪+红框标注：从渲染页裁出问题区域，画红框和编号标签。

用法:
  python3 crop_annotate.py --image pages/p016.png --box 0.17,0.12,0.44,0.16 --label M-02 --out figs/M-02.png
  # --box 为归一化坐标 (x0,y0,x1,y1)；--pad 控制裁剪留白比例，默认 0.6（框外扩）
依赖: Pillow。
"""
import argparse, os
from PIL import Image, ImageDraw, ImageFont


def font(size):
    for p in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(p):
            try: return ImageFont.truetype(p, size)
            except Exception: pass
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser(description="裁剪问题区域并加红框编号")
    ap.add_argument("--image", required=True, help="渲染页 PNG")
    ap.add_argument("--box", required=True, help="归一化框 x0,y0,x1,y1")
    ap.add_argument("--label", required=True, help="编号标签，如 M-02")
    ap.add_argument("--out", required=True, help="输出 PNG")
    ap.add_argument("--pad", type=float, default=0.6, help="裁剪留白（框宽/高的倍数），默认0.6")
    a = ap.parse_args()
    im = Image.open(a.image).convert("RGB"); W, H = im.size
    x0, y0, x1, y1 = [float(v) for v in a.box.split(",")]
    bx0, by0, bx1, by1 = x0*W, y0*H, x1*W, y1*H
    pw, ph = (bx1-bx0)*a.pad, (by1-by0)*a.pad + 40
    cx0, cy0 = max(0, int(bx0-pw)), max(0, int(by0-ph))
    cx1, cy1 = min(W, int(bx1+pw)), min(H, int(by1+ph*0.5))
    crop = im.crop((cx0, cy0, cx1, cy1))
    d = ImageDraw.Draw(crop)
    rx0, ry0, rx1, ry1 = bx0-cx0, by0-cy0, bx1-cx0, by1-cy0
    lw = max(3, crop.width // 300)
    d.rectangle([rx0, ry0, rx1, ry1], outline=(220, 0, 0), width=lw)
    f = font(max(20, crop.width // 28))
    tw = d.textlength(a.label, font=f) + 16; th = f.size + 12
    lx, ly = rx0, max(0, ry0 - th - 4)
    d.rectangle([lx, ly, lx+tw, ly+th], fill=(220, 0, 0))
    d.text((lx+8, ly+5), a.label, font=f, fill=(255, 255, 255))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    crop.save(a.out)
    print("written:", a.out, crop.size)


if __name__ == "__main__":
    main()
