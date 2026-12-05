"""P7: one image per course area with every checklist symbol written in the person's hand, the LaTeX
under each, and a coloured corner for how it was made (green own, blue MathWriting / SDT, orange
composed, red alias or fallback), to look at the compositions.

  python -m p7.sheet --name me_auto --out runs/p7/sheet      # -> runs/p7/sheet_<area>.png
"""
import argparse
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

COL = {"own": (40, 150, 60), "sdt": (60, 90, 200), "mw": (60, 90, 200), "special": (60, 90, 200), "cjk": (40, 150, 60),
       "compose": (230, 130, 20), "alias": (210, 40, 40), "fallback": (210, 40, 40), "missing": (0, 0, 0)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import p1.formula
    from p1.page import Pen
    from p3.write import Profile
    from p7.inventory import classify
    from p7.symbols import AREAS
    p1.formula.ENGINE = "tex"
    prof = Profile(a.name, messy=(0.0, 0.0))
    page = prof.page(1, "ruled_cream")
    w = page.math
    g = prof.gen
    own = set(g["own_warp"]) | set(g.get("ops_latex") or {}) | set("0123456789")
    sdt = {c for c in g["en"] if c.isalpha()} - own
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 14)
    except Exception:
        font = ImageFont.load_default()
    cw, ch, cols = 300, 170, 6
    for area, items in AREAS.items():
        rows = (len(items) + cols - 1) // cols
        im = Image.new("RGB", (cw * cols, ch * rows), "white")
        d = ImageDraw.Draw(im)
        for k, s in enumerate(items):
            ox, oy = (k % cols) * cw, (k // cols) * ch
            w.rng.seed(k)
            try:
                strokes, miss = w.strokes(s, em=62.0)
            except Exception as e:
                d.text((ox + 6, oy + 6), "ERR " + str(e)[:30], fill=(200, 0, 0), font=font)
                continue
            kinds = {classify(src, own, sdt) for _, src in w.last_src}
            worst = next((k_ for k_ in ("missing", "fallback", "alias", "compose") if k_ in kinds), None)
            if strokes:
                P = np.concatenate(strokes)
                lo, hi = P.min(0), P.max(0)
                sc = min((cw - 30) / max(hi[0] - lo[0], 1), (ch - 50) / max(hi[1] - lo[1], 1), 1.0)
                for st in strokes:
                    q = (st - lo) * sc + (ox + 15, oy + 10)
                    if len(q) > 1:
                        d.line([tuple(p) for p in q], fill=(20, 20, 25), width=3, joint="curve")
            d.text((ox + 6, oy + ch - 22), s[:38], fill=(90, 90, 90), font=font)
            if worst:
                d.rectangle([ox + cw - 18, oy + 4, ox + cw - 6, oy + 16], fill=COL[worst])
            d.rectangle([ox, oy, ox + cw - 1, oy + ch - 1], outline=(225, 225, 225))
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        im.save(f"{a.out}_{area}.png")
        print(f"{a.out}_{area}.png", len(items))


if __name__ == "__main__":
    main()
