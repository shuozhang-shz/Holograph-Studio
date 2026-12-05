"""P11 printable collection sheets (A4, one or more pages) for the four sheets of p11.sheets.

Same page geometry as the P3 paper sheet (p3.paper): four black 6 mm corner squares and a 3 mm
orientation square give the homography for photos and scans. New: a page code, six 3 mm squares
along the top edge (x = 30, 35, ... 55 mm, y = 12 mm): the first is always black, then 2 bits for
the sheet (p11.sheets.ORDER) and 3 bits for the page, so a pile of photos in any order is read
without saying which sheet or page each one is.

  python3 -m p11.paper              # glyphsheet/p11/<sheet>.html, layout json, PDFs (headless Chrome)
"""
import argparse
import json
import os

from p3.paper import BOX, FID, FID_SIZE, GAP, GUIDE, LINE_H, LINE_W, ORIENT, PAGE_H, PAGE_W, ROW, X0
from p11.sheets import MINUTES, ORDER, ORDER2, PRIVACY, SHEETS, TITLE

CODE_X, CODE_Y, CODE_S, CODE_STEP = 30.0, 12.0, 3.0, 5.0
Y_TOP, Y_MAX = 35.0, 273.0
OUT = "glyphsheet/p11"

INTRO = {
    "zh": ("用平时写字的笔（黑色或深蓝色最好），像平时写作业那样写，不用刻意工整。字写在浅色框或横线内，不要压到黑块。"
           "三种填法：打印后写，平放拍照或扫描（每页四个角的黑块都要拍进去，光线均匀）；或者在 iPad 上用 GoodNotes、"
           "Notability 等打开这个 PDF 直接写，再导出 PDF（效果最好）。"),
    "en": ("Use your usual pen (black or dark blue is best) and write as you do in homework; no need to be extra neat. "
           "Keep inside the light boxes and lines, off the black squares. Either print, write, and photograph or scan "
           "each page flat (all four corner squares in view, even light), or open this PDF on an iPad in GoodNotes, "
           "Notability or similar, write on it and export a PDF (best)."),
}
INTRO_SUPP = {
    "zh": ("这张表补充你作业里很少出现的字母、数字和符号；汉字从你交的手写作业 PDF 里学。写多少用多少，没把握的可以空着。"
           "用平时写作业的笔，照平时的样子写在浅色框里，不要压到黑块。最好在 iPad 上用 GoodNotes、Notability、备忘录等打开这个 PDF 直接写，"
           "再导出 PDF；也可以打印后拍照或扫描（四个角的黑块都要拍进去）。"),
    "en": ("This sheet adds the letters, digits and symbols your homework rarely shows; the rest is learned from your handwritten "
           "homework PDFs. Fill in as much as you like; blanks are fine. Write as usual inside the light boxes, off the black squares. "
           "Best: open this PDF on an iPad (GoodNotes, Notability, Notes...), write on it and export a PDF; or print, write and "
           "photograph or scan each page with all four corner squares in view."),
}
SUB = {"zh": {"box2": "每个写两遍", "box": "每个写一遍", "line": "写在横线上，照平时的大小和速度"},
       "en": {"box2": "twice each", "box": "once each", "line": "on the line, at your usual size and speed"}}
PAGE = {"zh": "第 {} 页，共 {} 页", "en": "page {} of {}"}


N_CODE = 7


def code_bits(sheet, page):
    """six squares as printed on the first sheets (ORDER); the supplement sheets (ORDER2) add a 7th
    black square, so sheets already printed keep their meaning"""
    if sheet in ORDER2:
        s = ORDER2.index(sheet)
        return [1, (s >> 1) & 1, s & 1, (page >> 2) & 1, (page >> 1) & 1, page & 1, 1]
    s = ORDER.index(sheet)
    return [1, (s >> 1) & 1, s & 1, (page >> 2) & 1, (page >> 1) & 1, page & 1, 0]


def decode(bits):
    """bits of the code squares -> (sheet, page) or None"""
    if not bits or bits[0] != 1:
        return None
    s = bits[1] * 2 + bits[2]
    lst = ORDER2 if len(bits) > 6 and bits[6] else ORDER
    if s >= len(lst):
        return None
    return lst[s], bits[3] * 4 + bits[4] * 2 + bits[5]


def layout(sheet):
    """-> pages: [{"cells": [...], "heads": [...]}]; cells as p3.paper.layout (mm, page-local),
    plus "page"."""
    S = SHEETS[sheet]
    lang = S["lang"]
    pages = [{"cells": [], "heads": []}]
    y = Y_TOP + (16.0 if True else 0.0)          # page 1: room for the introduction

    def room(h):
        nonlocal y
        if y + h > Y_MAX:
            pages.append({"cells": [], "heads": []})
            y = Y_TOP - 12.0

    for k, p in enumerate(S["parts"]):
        sub = SUB[lang]["line" if p["kind"] == "line" else ("box2" if p["need"] == 2 else "box")]
        first = True

        def head():
            nonlocal y
            pages[-1]["heads"].append({"x": X0, "y": y, "text": f"{k + 1}　{p['name']}" if lang == "zh" else f"{k + 1}  {p['name']}",
                                       "sub": sub if first else ("（续）" if lang == "zh" else "(continued)")})
            y += 5.5
        if p["kind"] == "box":
            its = [(j, i, t, l) for j in range(p["need"]) for i, (t, l) in enumerate(p["items"])]
            rows = [its[a:a + 10] for a in range(0, len(its), 10)]
            for r_i, row in enumerate(rows):
                room((5.5 if first or r_i == 0 else 0) + ROW + 1.0)
                if first or not pages[-1]["cells"] or pages[-1]["cells"][-1]["part"] != p["id"]:
                    head()
                    first = False
                for c, (j, i, t, l) in enumerate(row):
                    pages[-1]["cells"].append({"key": f"{p['id']}-{i}", "sample": j, "part": p["id"], "kind": "box",
                                               "text": t, "latex": l, "x": X0 + c * (BOX + GAP), "y": y + 4.0,
                                               "w": BOX, "h": BOX, "page": len(pages) - 1})
                y += ROW
            y += 0.8
        else:
            for i, (t, _) in enumerate(p["items"]):
                room((5.5 if first else 0) + 5.0 + LINE_H + 2.0)
                if first or pages[-1]["cells"] and pages[-1]["cells"][-1]["part"] != p["id"] or not pages[-1]["cells"]:
                    head()
                    first = False
                pages[-1]["cells"].append({"key": f"{p['id']}-{i}", "sample": 0, "part": p["id"], "kind": "line",
                                           "text": t, "latex": None, "x": X0, "y": y + 5.0, "w": LINE_W, "h": LINE_H,
                                           "page": len(pages) - 1})
                y += 5.0 + LINE_H + 2.0
            y += 0.5
    return pages


def html(sheet):
    S = SHEETS[sheet]
    lang = S["lang"]
    pages = layout(sheet)
    sq = lambda x, y, s: (f'<div style="position:absolute;left:{x - s / 2:.2f}mm;top:{y - s / 2:.2f}mm;'
                          f'width:{s}mm;height:{s}mm;background:#000"></div>')
    out = []
    for pi, pg in enumerate(pages):
        parts = [sq(x, y, FID_SIZE) for x, y in FID] + [sq(ORIENT[0], ORIENT[1], ORIENT[2])]
        for b, on in enumerate(code_bits(sheet, pi)):
            if on:
                parts.append(sq(CODE_X + b * CODE_STEP, CODE_Y, CODE_S))
        parts.append(f'<div class="t" style="left:70mm;top:10mm;font-size:7.5pt;color:#888">{TITLE[sheet]} · '
                     f'{PAGE[lang].format(pi + 1, len(pages))}</div>')
        if pi == 0:
            mins = MINUTES[S["size"]]
            parts.append(f'<div class="t" style="left:20mm;top:17mm;font-size:15pt;font-weight:700">{TITLE[sheet]}'
                         f'<span style="font-size:9pt;font-weight:400;color:#555;margin-left:4mm">'
                         f'{"约 %d 分钟" % mins if lang == "zh" else "about %d minutes" % mins}</span></div>')
            parts.append('<div class="t" style="left:20mm;top:24mm;width:172mm;white-space:normal;font-size:8.4pt;'
                         f'line-height:1.45;color:#333">{(INTRO_SUPP if S["size"] == "supp" else INTRO)[lang]}</div>')
        for h in pg["heads"]:
            parts.append(f'<div class="t" style="left:{h["x"]}mm;top:{h["y"]:.2f}mm;font-size:10pt;font-weight:700">{h["text"]}'
                         f'<span style="font-weight:400;color:#555;font-size:8.4pt;margin-left:3mm">{h["sub"]}</span></div>')
        for c in pg["cells"]:
            if c["kind"] == "box":
                cls = "lab" if c["part"] == "zh" else "lab m"
                parts.append(f'<div class="{cls}" style="left:{c["x"]:.2f}mm;top:{c["y"] - 4.2:.2f}mm;width:{c["w"]}mm">{c["text"]}</div>')
                parts.append(f'<div class="box" style="left:{c["x"]:.2f}mm;top:{c["y"]:.2f}mm;width:{c["w"]}mm;height:{c["h"]}mm"></div>')
                if c["part"] != "zh":
                    parts.append(f'<div class="base" style="left:{c["x"]:.2f}mm;top:{c["y"] + c["h"] * 0.74:.2f}mm;width:{c["w"]}mm"></div>')
            else:
                cls = "t m" if c["part"] == "fm" else "t"
                parts.append(f'<div class="{cls}" style="left:{c["x"]}mm;top:{c["y"] - 4.6:.2f}mm;font-size:9.6pt">{c["text"]}</div>')
                parts.append(f'<div class="box" style="left:{c["x"]}mm;top:{c["y"]:.2f}mm;width:{c["w"]}mm;height:{c["h"]}mm;border-style:dotted"></div>')
                parts.append(f'<div class="base" style="left:{c["x"]}mm;top:{c["y"] + c["h"] * 0.78:.2f}mm;width:{c["w"]}mm;border-top-style:solid"></div>')
        parts.append(f'<div class="t" style="left:20mm;top:280.5mm;width:170mm;white-space:normal;font-size:7.3pt;color:#666">{PRIVACY[lang]}</div>')
        out.append('<div class="page">' + "".join(parts) + "</div>")
    css = f"""@page {{ size: A4; margin: 0; }}
html, body {{ margin: 0; padding: 0; background: #fff; }}
.page {{ position: relative; width: 210mm; height: 297mm; overflow: hidden; background: #fff; color: #111; page-break-after: always;
        font-family: "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", "Helvetica Neue", sans-serif; }}
.page:last-child {{ page-break-after: auto; }}
.t {{ position: absolute; white-space: nowrap; }}
.m {{ font-family: "STIX Two Text", "Times New Roman", serif; }}
.lab {{ position: absolute; text-align: center; font-size: 9pt; line-height: 4mm; color: #333; }}
.lab.m {{ font-size: 10pt; }}
.box {{ position: absolute; box-sizing: border-box; border: 0.25mm solid {GUIDE}; border-radius: 0.6mm; }}
.base {{ position: absolute; border-top: 0.2mm dashed {GUIDE}; }}"""
    return (f'<!doctype html><html lang="{"zh-CN" if lang == "zh" else "en"}"><head><meta charset="utf-8"><title>{TITLE[sheet]}</title>'
            f'<style>{css}</style></head><body>' + "".join(out) + "</body></html>")


PDF_NAME = {"supp_zh": "holograph_字迹补充表.pdf", "supp_en": "holograph_supplement.pdf", "short_zh": "holograph_收集单_短表.pdf", "long_zh": "holograph_收集单_长表.pdf",
            "short_en": "holograph_sheet_short.pdf", "long_en": "holograph_sheet_long.pdf"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    for s in ORDER + ORDER2:
        open(f"{OUT}/{s}.html", "w", encoding="utf-8").write(html(s))
        pages = layout(s)
        json.dump({"sheet": s, "page_mm": [PAGE_W, PAGE_H], "fiducials": FID, "fid_size": FID_SIZE, "orient": ORIENT,
                   "code": {"x": CODE_X, "y": CODE_Y, "s": CODE_S, "step": CODE_STEP},
                   "pages": pages}, open(f"{OUT}/{s}_layout.json", "w"), ensure_ascii=False, indent=1)
        print(s, f"{len(pages)} page(s), {sum(len(p['cells']) for p in pages)} writing areas", flush=True)
        if not a.no_pdf:
            import subprocess
            chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--print-to-pdf={OUT}/{PDF_NAME[s]}", "file://" + os.path.abspath(f"{OUT}/{s}.html")],
                           check=True, capture_output=True)


if __name__ == "__main__":
    main()
