"""Side-by-side check of the PDF sheet reader: original ink (filled outlines) next to the
extracted centre lines drawn with a 0.35 mm pen, per writing area, plus pixel precision/recall.

  python3 -m p3.compare_pdf --pdf data/p3/me/sheet_filled.pdf --name me --out runs/p3/compare_me.png
"""
import argparse
import glob
import json

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from p3.paper import layout
from p3.paper_pdf import ink_paths, page_info, pdf_objects, to_mm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--name", default="me")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    b = open(args.pdf, "rb").read()
    _, mb = page_info(pdf_objects(b))
    R = 16.0
    W, H = int(210 * R), int(297 * R)
    orig = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(orig)
    for subs in ink_paths(b):
        for s in subs:
            q = [tuple(v) for v in to_mm(s, mb) * R]
            if len(q) >= 3:
                d.polygon(q, fill=0)
    ext = Image.new("L", (W, H), 255)
    e = ImageDraw.Draw(ext)
    cells, _, _ = layout()
    docs = {json.load(open(p))["key"]: json.load(open(p)) for p in glob.glob(f"data/p3/export/{args.name}/p3/*.json")}
    for c in cells:
        dd = docs.get(c["key"])
        if not dd or len(dd["samples"]) <= c["sample"]:
            continue
        u = c["w"] if c["kind"] == "box" else c["h"]
        for st in dd["samples"][c["sample"]]["strokes"]:
            q = [((p[0] * u + c["x"]) * R, (p[1] * u + c["y"]) * R) for p in st]
            if len(q) == 1:
                x, y = q[0]
                e.ellipse([x - 3, y - 3, x + 3, y + 3], fill=0)
            else:
                e.line(q, fill=0, width=int(0.35 * R), joint="curve")
    O = np.asarray(orig) < 128
    E = np.asarray(ext) < 128
    Od = np.asarray(orig.filter(ImageFilter.MinFilter(5))) < 128
    Ed = np.asarray(ext.filter(ImageFilter.MinFilter(5))) < 128
    print(f"extracted ink on the original (+0.13 mm): {(E & Od).sum() / E.sum():.3f}; "
          f"original ink covered by the extraction (+0.13 mm): {(O & Ed).sum() / O.sum():.3f}")
    tiles = []
    for c in cells:
        if c["kind"] != "box":
            continue
        box = tuple(int(v * R) for v in (c["x"] - 0.5, c["y"] - 0.5, c["x"] + c["w"] + 0.5, c["y"] + c["h"] + 0.5))
        a, bb = orig.crop(box), ext.crop(box)
        t = Image.new("L", (a.width * 2 + 6, a.height), 255)
        t.paste(a, (0, 0))
        t.paste(bb, (a.width + 6, 0))
        tiles.append(t)
    cols = 6
    tw, th = tiles[0].size
    sheet = Image.new("L", (cols * (tw + 14), ((len(tiles) + cols - 1) // cols) * (th + 10)), 255)
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * (tw + 14), (i // cols) * (th + 10)))
    lines = []
    for c in cells:
        if c["kind"] == "line":
            box = tuple(int(v * R) for v in (c["x"], c["y"] - 2, c["x"] + c["w"], c["y"] + c["h"] + 2))
            lines += [orig.crop(box), ext.crop(box)]
    lh = sum(im.height + 6 for im in lines)
    full = Image.new("L", (max(sheet.width, lines[0].width), sheet.height + lh + 20), 255)
    full.paste(sheet, (0, 0))
    y = sheet.height + 20
    for im in lines:
        full.paste(im, (0, y))
        y += im.height + 6
    full.save(args.out)
    print(args.out, full.size)


if __name__ == "__main__":
    main()
