"""How loosely are fractions written? A fraction detector on raw strokes (mm), run on the
user's homework pages and on generated formulas, so the formula writer's looseness can be set to
the user's.

  bar          a stroke at least 3 mm wide, flat (height <= 0.15 x width) and straight (path
               length <= 1.15 x width), with ink right above and right below it
  numerator    other strokes centred within the bar's x-range (+-15%), lying above it within
               9 mm; denominator: the same below. Both must be at least 1.5 mm tall.
  measures     num_off / den_off: centre offset from the bar's centre, / bar length
               overhang: bar length / the wider of numerator and denominator
               gap_num / gap_den: bar to numerator bottom / denominator top, / that part's height

  python -m p3.fractions          # -> runs/p3/fractions.json
"""
import json
import pickle

import numpy as np


def find_fractions(strokes):
    S = [np.asarray(s, float) for s in strokes if len(s) > 1]
    boxes = [(s[:, 0].min(), s[:, 1].min(), s[:, 0].max(), s[:, 1].max()) for s in S]
    out = []
    for i, s in enumerate(S):
        x0, y0, x1, y1 = boxes[i]
        w, h = x1 - x0, y1 - y0
        L = np.hypot(*np.diff(s, axis=0).T).sum()
        if w < 3.0 or h > 0.15 * w or L > 1.15 * w:
            continue
        by = (y0 + y1) / 2
        lo, hi = x0 - 0.15 * w, x1 + 0.15 * w
        num, den = [], []
        for j, b in enumerate(boxes):
            if j == i:
                continue
            cx = (b[0] + b[2]) / 2
            if not (lo <= cx <= hi):
                continue
            if b[3] <= by + 0.4 and b[3] >= by - 9 and b[1] < by - 0.3:
                num.append(b)
            elif b[1] >= by - 0.4 and b[1] <= by + 9 and b[3] > by + 0.3:
                den.append(b)
        if not num or not den:
            continue
        N = (min(b[0] for b in num), min(b[1] for b in num), max(b[2] for b in num), max(b[3] for b in num))
        D = (min(b[0] for b in den), min(b[1] for b in den), max(b[2] for b in den), max(b[3] for b in den))
        nh, dh = N[3] - N[1], D[3] - D[1]
        if nh < 1.5 or dh < 1.5:
            continue
        c = (x0 + x1) / 2
        out.append({"num_off": ((N[0] + N[2]) / 2 - c) / w, "den_off": ((D[0] + D[2]) / 2 - c) / w,
                    "overhang": w / max(N[2] - N[0], D[2] - D[0]),
                    "gap_num": (by - N[3]) / nh, "gap_den": (D[1] - by) / dh, "bar_mm": w, "frac_h": D[3] - N[1],
                    "bar_tilt": float(np.degrees(np.arctan2(s[-1, 1] - s[0, 1], s[-1, 0] - s[0, 0]))) if s[-1, 0] > s[0, 0]
                    else float(np.degrees(np.arctan2(s[0, 1] - s[-1, 1], s[0, 0] - s[-1, 0])))})
    return out


def inline_heights(pages, chars):
    """Heights (mm, numerator top to denominator bottom) of the fractions the person wrote inside
    a line of text: rows with at least two harvested Chinese characters (p3.homework harvest)."""
    from collections import defaultdict
    from p3.homework import rows_of
    cjk = defaultdict(int)
    for c, v in chars.items():
        if "\u4e00" <= c <= "\u9fff":
            for g in v:
                cjk[(g["file"], g["page"], g["row"])] += 1
    out = []
    for p in pages:
        for r, S in rows_of(p).items():
            if cjk[(p["file"], p["page"], r)] >= 2:
                out += [f["frac_h"] for f in find_fractions(S)]
    return out


def summary(fr):
    keys = ("num_off", "den_off", "overhang", "gap_num", "gap_den", "bar_mm", "bar_tilt")
    res = {"n": len(fr)}
    for k in keys:
        v = np.array([f[k] for f in fr])
        res[k] = {"mean": float(v.mean()), "sd": float(v.std()), "median": float(np.median(v))}
    return res


def generated(n_pages=6):
    from p1.page import DPI
    from p2.scenes import FORMULAS, SCENES, build
    from p3.demo import P3_PAGES, Ctx
    ctx = Ctx()
    mm = 25.4 / DPI
    fr = []
    for k in range(n_pages):
        for f in FORMULAS + ["\\frac{P(AB)}{P(B)} = \\frac{p^{2}(1-p)}{p}", "\\frac{5\\%}{95\\%} = \\frac{1}{19}"]:
            page = ctx.page("me", seed=900 + k, paper="ruled_cream")
            try:
                page.line(f"${f}$", 0.0)
            except (KeyError, ValueError):
                continue
            for g in page.glyphs:
                if g["kind"] == "math":
                    fr += find_fractions([q * mm for q in g["strokes"]])
    return fr


def main():
    pages = pickle.load(open("data/p3/me/hw_pages.pkl", "rb"))
    real = []
    for p in pages:
        real += find_fractions(p["strokes"])
    gen = generated()
    res = {"real_homework": summary(real), "generated": summary(gen)}
    json.dump(res, open("runs/p3/fractions.json", "w"), indent=1)
    print(f"fractions found: real {len(real)}, generated {len(gen)}")
    for k in ("num_off", "den_off", "overhang", "gap_num", "gap_den", "bar_mm", "bar_tilt"):
        a, b = res["real_homework"][k], res["generated"][k]
        print(f"{k:9s} real mean {a['mean']:7.3f} sd {a['sd']:6.3f}   generated mean {b['mean']:7.3f} sd {b['sd']:6.3f}")


if __name__ == "__main__":
    main()
