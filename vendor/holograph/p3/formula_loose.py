"""How loosely are scripts, roots and matrices written? Detectors on raw strokes / character
boxes, run on the user's homework and on generated formulas (same detectors), so the formula
writer's looseness can be matched to the user's (like p3.fractions for fractions).

  scripts   in a sequence of character boxes (left to right), a box right after a base box that
            is clearly smaller (h < 0.75 base) and raised (superscript: its bottom above the base's
            middle) or lowered (subscript: its top below the base's middle):
              size  h / base h;  raise  (base bottom - script bottom) / base h (sub: negative);
              gapx  (script x0 - base x1) / base h
  roots     a stroke that goes down to its lowest point, up to its highest point, then runs
            right flat for at least 40% of its width:
              tick  (x at the top - x start) / height;  bar_tilt  degrees (negative = rising);
              over  (bar end - content right) / height;  clear  (content top - bar) / height
  matrices  a left bracket stroke (tall, narrow, bulging left) and a right one facing it at the
            same height; the strokes in between are clustered into rows and columns:
              row_sd  sd of entry centre y within a row / row pitch
              col_sd  sd of entry centre x within a column / column pitch
              bracket  bracket height / content height

  python -m p3.formula_loose       # -> runs/p3/formula_loose.json
"""
import json
import pickle
from collections import defaultdict

import numpy as np

TEST = ["x^{2} + y^{2} = r^{2}", "a_{n} = 2^{n} - 1", "S_{n} = 2^{n+1} - n - 2", "e^{x} = 1 + x + x^{2}",
        "P(X = k) = p^{k}(1-p)^{n-k}", "x_{1} + x_{2} = 3", "\\sqrt{x^{2} + 1}", "T = 2\\pi\\sqrt{\\frac{l}{g}}",
        "\\sqrt{3} + \\sqrt{2}", "\\sqrt{b^{2} - 4ac}", "\\begin{pmatrix} 1 & 2 \\\\ 3 & 4 \\end{pmatrix}",
        "A = \\begin{pmatrix} 1 & 0 & 2 \\\\ 0 & 1 & 1 \\\\ 1 & 0 & 1 \\end{pmatrix}",
        "\\begin{pmatrix} -2 & 1 \\\\ 1.5 & -0.5 \\end{pmatrix}", "\\begin{pmatrix} x_{1} \\\\ x_{2} \\\\ x_{3} \\end{pmatrix}"]


# ------------------------------------------------------------------ scripts
def scripts_in(boxes, alnum=None):
    """boxes: [(x0, y0, x1, y1)] sorted by x0 (y down); alnum: same-length flags, True where the
    box is a letter or digit (both base and script must be, so punctuation is not a 'script')."""
    out = []
    for i, (a, b) in enumerate(zip(boxes, boxes[1:])):
        if alnum is not None and not (alnum[i] and alnum[i + 1]):
            continue
        ha, hb = a[3] - a[1], b[3] - b[1]
        if ha <= 0 or hb <= 0 or hb > 0.75 * ha:
            continue
        gapx = (b[0] - a[2]) / ha
        if gapx > 0.6 or gapx < -0.3:
            continue
        mid = (a[1] + a[3]) / 2
        if b[3] <= mid:
            kind = "sup"
        elif b[1] >= mid:
            kind = "sub"
        else:
            continue
        out.append({"kind": kind, "size": hb / ha, "raise": (a[3] - b[3]) / ha, "gapx": gapx})
    return out


# ------------------------------------------------------------------ roots
def roots_in(strokes):
    S = [np.asarray(s, float) for s in strokes if len(s) > 5]
    out = []
    for i, s in enumerate(S):
        x0, y0 = s.min(0)
        x1, y1 = s.max(0)
        w, h = x1 - x0, y1 - y0
        if w < 4 or h < 2.5:
            continue
        b = int(np.argmax(s[:, 1]))                    # lowest point
        t = b + int(np.argmin(s[b:, 1]))               # highest point after it
        if b < 1 or t <= b or t >= len(s) - 2:
            continue
        bar = s[t:]
        bw = bar[-1, 0] - bar[0, 0]
        if bw < 0.4 * w or np.ptp(bar[:, 1]) > 0.25 * max(bw, 1e-6) or s[0, 0] > x0 + 0.3 * w:
            continue
        content = [c for j, c in enumerate(S) if j != i and bar[0, 0] <= (c[:, 0].min() + c[:, 0].max()) / 2 <= bar[-1, 0]
                   and c[:, 1].min() > bar[:, 1].min() - 0.5 and c[:, 1].max() < y1 + 1.0]
        if not content:
            continue
        C = np.concatenate(content)
        out.append({"tick": (s[t, 0] - s[0, 0]) / h,
                    "bar_tilt": float(np.degrees(np.arctan2(bar[-1, 1] - bar[0, 1], bw))),
                    "over": (bar[-1, 0] - C[:, 0].max()) / h,
                    "clear": (C[:, 1].min() - bar[:, 1].mean()) / h,
                    "height_ratio": h / max(np.ptp(C[:, 1]), 1e-6)})
    return out


# ------------------------------------------------------------------ matrices
def matrices_in(strokes, char_h):
    S = [np.asarray(s, float) for s in strokes if len(s) > 2]
    box = [(s[:, 0].min(), s[:, 1].min(), s[:, 0].max(), s[:, 1].max()) for s in S]
    lefts, rights = [], []
    for i, (s, b) in enumerate(zip(S, box)):
        w, h = b[2] - b[0], b[3] - b[1]
        if h < 2.2 * char_h or w > 0.35 * h:
            continue
        mid = s[np.argmin(np.abs(s[:, 1] - (b[1] + b[3]) / 2)), 0]
        ends = (s[0, 0] + s[-1, 0]) / 2
        if mid < ends - 0.05 * h:
            lefts.append(i)
        elif mid > ends + 0.05 * h:
            rights.append(i)
    out = []
    for i in lefts:
        L = box[i]
        cands = [j for j in rights if box[j][0] > L[2] and box[j][0] - L[2] < 30 * char_h / 4.6 * 4.6
                 and min(L[3], box[j][3]) - max(L[1], box[j][1]) > 0.7 * (L[3] - L[1])]
        if not cands:
            continue
        j = min(cands, key=lambda k: box[k][0])
        R = box[j]
        inside = [k for k, b in enumerate(box) if k not in (i, j) and L[2] - 0.2 <= (b[0] + b[2]) / 2 <= R[0] + 0.2
                  and max(L[1], R[1]) - 0.5 <= (b[1] + b[3]) / 2 <= min(L[3], R[3]) + 0.5]
        if len(inside) < 3:
            continue
        # entries: merge strokes whose boxes overlap or nearly touch
        ent = []
        for k in sorted(inside, key=lambda k: box[k][0]):
            b = list(box[k])
            for e in ent:
                if b[0] <= e[2] + 0.25 * char_h and b[2] >= e[0] - 0.25 * char_h and b[1] <= e[3] + 0.1 * char_h and b[3] >= e[1] - 0.1 * char_h:
                    e[0], e[1], e[2], e[3] = min(e[0], b[0]), min(e[1], b[1]), max(e[2], b[2]), max(e[3], b[3])
                    break
            else:
                ent.append(b)
        cy = np.array([(e[1] + e[3]) / 2 for e in ent])
        cx = np.array([(e[0] + e[2]) / 2 for e in ent])
        order = np.argsort(cy)
        rows, cur = [], [order[0]]
        for a, b in zip(order, order[1:]):
            if cy[b] - cy[a] > 0.6 * char_h:
                rows.append(cur)
                cur = []
            cur.append(b)
        rows.append(cur)
        if len(rows) < 2:
            continue
        ncol = int(np.median([len(r) for r in rows]))
        rows = [sorted(r, key=lambda k: cx[k]) for r in rows if len(r) == ncol]
        if len(rows) < 2 or ncol < 1:
            continue
        pitch_y = np.median(np.diff(sorted(np.mean([cy[k] for k in r]) for r in rows)))
        row_sd = float(np.median([np.std([cy[k] for k in r]) for r in rows]) / pitch_y) if ncol > 1 else np.nan
        col_sd = np.nan
        if ncol > 1:
            cols = [[r[c] for r in rows] for c in range(ncol)]
            pitch_x = np.median(np.diff([np.mean([cx[k] for k in col]) for col in cols]))
            col_sd = float(np.median([np.std([cx[k] for k in col]) for col in cols]) / pitch_x)
        content_h = max(e[3] for e in ent) - min(e[1] for e in ent)
        out.append({"rows": len(rows), "cols": ncol, "row_sd": row_sd, "col_sd": col_sd,
                    "bracket": ((L[3] - L[1]) + (R[3] - R[1])) / 2 / max(content_h, 1e-6)})
    return out


def summary(items, keys):
    res = {"n": len(items)}
    for k in keys:
        v = np.array([x[k] for x in items if x.get(k) is not None and np.isfinite(x[k])])
        if len(v):
            res[k] = {"mean": float(v.mean()), "sd": float(v.std()), "median": float(np.median(v))}
    return res


def real():
    return real_from(pickle.load(open("data/p3/me/hw_pages.pkl", "rb")), pickle.load(open("data/p3/me/hw_style.pkl", "rb")))


def real_from(pages, st):
    rows = defaultdict(list)
    for r in st["rows"]:
        ok = r["kind"] in ("digit", "latin") and r["logp"] >= np.log(0.3)
        rows[(r["page"], r["line"])].append(((r["x0"], r["y0"], r["x1"], r["y1"]), ok))
    sc = []
    for v in rows.values():
        v.sort(key=lambda t: t[0][0])
        sc += scripts_in([t[0] for t in v], [t[1] for t in v])
    rt, mx = [], []
    char_h = st["paper"]["hc_over_spacing"] * st["paper"]["spacing_mm"]
    if not np.isfinite(char_h):
        char_h = st["paper"].get("hc_mm", 4.6)
    for p in pages:
        rt += roots_in(p["strokes"])
        mx += matrices_in(p["strokes"], char_h)
    return sc, rt, mx


def generated(reps=8):
    from p1.page import DPI
    from p3.demo import Ctx
    ctx = Ctx()
    mm = 25.4 / DPI
    sc, rt, mx = [], [], []
    for k in range(reps):
        for f in TEST:
            page = ctx.page("me", seed=700 + k, paper="ruled_cream")
            page.line(f"${f}$", 0.0)
            lb = sorted(page.math.last_boxes, key=lambda x: x["box"][0])
            sc += scripts_in([x["box"] for x in lb], [x["label"].isalnum() and len(x["label"]) == 1 for x in lb])
            S = [q * mm for g in page.glyphs if g["kind"] == "math" for q in g["strokes"]]
            rt += roots_in(S)
            char_h = 0.69 * 6.72
            mx += matrices_in(S, char_h)
    return sc, rt, mx


def main():
    r_sc, r_rt, r_mx = real()
    g_sc, g_rt, g_mx = generated()
    res = {}
    for name, (a, b, keys) in {"sup": ([x for x in r_sc if x["kind"] == "sup"], [x for x in g_sc if x["kind"] == "sup"], ("size", "raise", "gapx")),
                               "sub": ([x for x in r_sc if x["kind"] == "sub"], [x for x in g_sc if x["kind"] == "sub"], ("size", "raise", "gapx")),
                               "root": (r_rt, g_rt, ("tick", "bar_tilt", "over", "clear", "height_ratio")),
                               "matrix": (r_mx, g_mx, ("row_sd", "col_sd", "bracket"))}.items():
        res[name] = {"real": summary(a, keys), "generated": summary(b, keys)}
        print(f"{name}: real n={len(a)}, generated n={len(b)}")
        for k in keys:
            ra, gb = res[name]["real"].get(k), res[name]["generated"].get(k)
            fmt = lambda d: f"mean {d['mean']:7.3f} median {d['median']:7.3f} sd {d['sd']:6.3f}" if d else "      -"
            print(f"   {k:12s} real {fmt(ra)}   generated {fmt(gb)}")
    json.dump(res, open("runs/p3/formula_loose.json", "w"), indent=1)


if __name__ == "__main__":
    main()
