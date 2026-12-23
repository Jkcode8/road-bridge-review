#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成虚构示例工程（说明 docx + 图纸 PDF），故意埋 8 类矛盾，答案见 expected.md。
用法: python3 examples/generate_examples.py   # 在本目录生成两个文件
工程/桥名/数值均为虚构，仅供验证 skill 装对没、输出长什么样。"""
import os
HERE = os.path.dirname(os.path.abspath(__file__))


def make_docx():
    from docx import Document
    d = Document()
    d.add_heading("示例市滨河路桥工程", 0)
    d.add_paragraph("初步设计 · 道路桥梁设计说明（虚构示例）")
    d.add_paragraph("编制单位：示例市政设计院　日期：2026年1月")
    d.add_heading("1 工程概况", 1)
    d.add_paragraph("本工程含甲桥、乙桥两座跨河桥梁。甲桥跨径组合为1×36m，桥宽12m；乙桥全长36m，桥宽10m。设计荷载城-A级，地震动峰值加速度0.10g。")
    d.add_heading("2 设计依据", 1)
    d.add_paragraph("《公路桥涵设计通用规范》JTG D60-2015；《城市桥梁设计规范》CJJ 11-2011；《公路路基设计规范》JTG/T D32-2012。")
    d.add_heading("3 桥梁设计", 1)
    d.add_paragraph("表3.2-1 主要参数：甲桥总长48m，桥宽12m，D60型伸缩缝；乙桥总长36m，桥宽10m。")
    d.add_paragraph("甲桥桥面铺装：10cm沥青混凝土+防水层+8cm C40现浇层。车行道宽8m。")
    d.add_paragraph("甲桥设计洪水位8.50m（P=1%）。梁底高程及防洪净空复核见图纸。")
    d.add_paragraph("支座采用板式橡胶支座，甲桥共18套。")
    d.save(os.path.join(HERE, "示例说明.docx"))


def page(doc, title, lines, fig):
    import fitz
    p = doc.new_page(width=1191, height=842)  # A3 横
    p.draw_rect(p.rect, color=(0, 0, 0), width=1)
    y = 90
    p.insert_text((80, y), title, fontsize=26, fontname="china-s"); y += 60
    for ln in lines:
        p.insert_text((80, y), ln, fontsize=19, fontname="china-s"); y += 42
    # 示意桥型线
    p.draw_line((150, 560), (1040, 560), width=3)
    p.draw_line((250, 560), (250, 680), width=3); p.draw_line((940, 560), (940, 680), width=3)
    p.draw_line((150, 700), (1040, 700), color=(0, 0, 1), width=1)
    # 图框
    p.draw_rect(fitz.Rect(760, 740, 1150, 815), width=1)
    p.insert_text((780, 772), "示例市滨河路桥工程  施工图设计", fontsize=16, fontname="china-s")
    p.insert_text((780, 802), f"图号 {fig}    示例市政设计院", fontsize=16, fontname="china-s")


def make_pdf():
    import fitz
    doc = fitz.open()
    page(doc, "图纸目录", ["QL-01  甲桥桥型布置图", "QL-02  甲桥横断面图",
                          "QL-03  甲桥下部构造图", "QL-04  主要工程量表",
                          "QL-05  乙桥桥型布置图"], "QL-00")
    page(doc, "甲桥桥型布置图", ["全长4200cm，跨径组合1×36m，桥宽12m",
                                "起终桩号 K0+010.000～K0+052.000",
                                "D40型伸缩缝 2道", "桥面高程11.20m",
                                "地震动峰值加速度0.05g"], "QL-01")
    page(doc, "甲桥横断面图", ["桥宽12m = 0.5护栏+1.5人行道+8车行道+1.5人行道+0.5护栏",
                              "铺装：6cm沥青混凝土+防水层+8cm C40现浇层"], "QL-02")
    page(doc, "主要工程量表", ["甲桥沥青铺装面积 480㎡", "甲桥支座 18套",
                              "甲桥挖方合计 300m³（分项120m³、60m³）",
                              "甲桥台背填土 1234.5m³，乙桥台背填土 1234.5m³",
                              "伸缩缝 80型 24m", "乙桥C40铺装体积 90m³"], "QL-04")
    page(doc, "乙桥桥型布置图", ["全长36m，桥宽10m", "起点地名 至 终点地名",
                                "D60型伸缩缝 2道"], "QL-05")
    doc.save(os.path.join(HERE, "示例图纸.pdf"))


if __name__ == "__main__":
    make_docx(); make_pdf()
    print("已生成 示例说明.docx / 示例图纸.pdf（虚构，矛盾清单见 expected.md）")
