#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描件 OCR 兜底：页面无文字层/文字过少时识别渲染图文字。

用法:
  python3 ocr.py --image 页.png [--lang chi_sim+eng]
  python3 ocr.py --check          # 只检查 tesseract 是否可用
依赖（可选，不进 requirements 必选）: 系统装 tesseract + 中文语言包
  Windows: https://github.com/UB-Mannheim/tesseract/wiki 安装时勾选 Chinese Simplified
  macOS:   brew install tesseract tesseract-lang
  Ubuntu:  sudo apt install tesseract-ocr tesseract-ocr-chi-sim
没装时优雅降级：打印安装指引并以退出码 3 结束，调用方据此在简报注明「扫描页未 OCR，需目视」。
OCR 结果必有错字（数字尤其），只作线索，结论须回渲染图目视复核。
"""
import argparse, shutil, subprocess, sys

INSTALL = ("未检测到 tesseract，扫描页无法 OCR（不影响其余流程，简报会注明需目视）。\n"
           "安装（可选，装一次）:\n"
           "  Windows: https://github.com/UB-Mannheim/tesseract/wiki （安装时勾选 Chinese Simplified）\n"
           "  macOS:   brew install tesseract tesseract-lang\n"
           "  Ubuntu:  sudo apt install tesseract-ocr tesseract-ocr-chi-sim")

def available():
    return shutil.which("tesseract") is not None

def ocr_image(path, lang="chi_sim+eng"):
    """返回识别文本；tesseract 不可用返回 None。"""
    if not available(): return None
    r = subprocess.run(["tesseract", path, "stdout", "-l", lang, "--psm", "6"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        # 语言包缺失时退英文
        r = subprocess.run(["tesseract", path, "stdout", "-l", "eng", "--psm", "6"],
                           capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None

def main():
    ap = argparse.ArgumentParser(description="扫描页 OCR（tesseract 中文，可选依赖）")
    ap.add_argument("--image", help="页面渲染图 png")
    ap.add_argument("--lang", default="chi_sim+eng")
    ap.add_argument("--check", action="store_true", help="只检查 tesseract 是否可用")
    a = ap.parse_args()
    if a.check or not a.image:
        if available():
            print("tesseract 可用:", shutil.which("tesseract"))
        else:
            print(INSTALL); sys.exit(3)
        return
    text = ocr_image(a.image, a.lang)
    if text is None:
        print(INSTALL, file=sys.stderr); sys.exit(3)
    print(text)

if __name__ == "__main__":
    main()
