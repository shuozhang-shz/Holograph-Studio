"""P6: are formulas set as wide as the person writes them? TeX puts more space around relations and
binary operators than mathtext; compare both with the person's own homework.

  python -m p6.spacing --name me_auto --docs tests/courses/*.md p3/samples/*.md --out runs/p6/spacing.json

Real: the harvested characters (data/p3/<name>/chars.pkl, each with its file, page and row) are put
back into their rows; for a confident triple a, op, b next to each other (op in = + -, a and b a digit
or letter, nothing harvested in between) the gaps a|op and op|b, and for two digits next to each
other the gap between them, all divided by the row's median digit height.
Generated: the same gaps from the formula writer's drawn boxes, for every formula of the documents,
laid out by TeX and by mathtext.
"""
import argparse
import collections
import json
import os
import pickle

import numpy as np

OPS = {"=": "=", "+": "+", "-": "-", "−": "-"}


def is_an(c):
    return len(c) == 1 and c.isascii() and c.isalnum()


def gaps_from_rows(rows):
    """rows: [[(label, (x0, y0, x1, y1))] sorted by x0] -> {"op_side": [...], "dd": [...]} / digit height"""
    out = collections.defaultdict(list)
    for row in rows:
        hs = [b[3] - b[1] for l, b in row if l.isdigit()]
        if len(hs) < 2:
            continue
        h = float(np.median(hs))
        for i in range(len(row)):
            l, b = row[i]
            if l in OPS and 0 < i < len(row) - 1:
                (la, ba), (lb, bb) = row[i - 1], row[i + 1]
                if is_an(la) and is_an(lb):
                    g1, g2 = (b[0] - ba[2]) / h, (bb[0] - b[2]) / h
                    if -0.3 < g1 < 1.5 and -0.3 < g2 < 1.5:
                        out[OPS[l]] += [g1, g2]
            if i + 1 < len(row) and l.isdigit() and row[i + 1][0].isdigit():
                g = (row[i + 1][1][0] - b[2]) / h
                if -0.3 < g < 1.0:
                    out["dd"].append(g)
    return out


def real_rows(name, min_p=0.5):
    """every segmented character of the person's pages (style.pkl rows: all of them, with the
    recogniser's label), back in their rows; characters read with p < min_p get the label "?",
    so they still count as neighbours but never as a, op or b"""
    import math
    st = pickle.load(open(f"data/p3/{name}/style.pkl", "rb"))
    rows = collections.defaultdict(list)
    for c in st["rows"]:
        lab = c["ch"] if c.get("logp", -9) >= math.log(min_p) else "?"
        rows[(c["page"], c["line"])].append((c["pos"], lab, (c["x0"], c["y0"], c["x1"], c["y1"])))
    out = []
    for r in rows.values():
        r.sort()
        out.append([(l, b) for _, l, b in r])
    return out


LAB = {"\\minus": "-"}


def gen_rows(w, fs, em, reps=3):
    rows = []
    for f in fs:
        for r in range(reps):
            w.rng.seed(77 * r + len(f))
            try:
                w.strokes(f, em=em)
            except Exception:
                continue
            row = [(LAB.get(b["label"], b["label"]), tuple(b["box"])) for b in w.last_boxes
                   if b.get("size", 1.0) > 0.85 * max(x.get("size", 1.0) for x in w.last_boxes)]
            row.sort(key=lambda t: t[1][0])
            rows.append(row)
    return rows


def summary(g):
    return {k: {"n": len(v), "median": float(np.median(v)), "p25": float(np.percentile(v, 25)), "p75": float(np.percentile(v, 75))}
            for k, v in g.items() if len(v) >= 5}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--docs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import p1.formula
    from p3.write import Profile, doc_formulas
    from p6 import texmath
    from p6.doc import parse_file
    res = {"real": summary(gaps_from_rows(real_rows(a.name)))}
    fs = set()
    for d in a.docs:
        fs |= set(doc_formulas(parse_file(d)[0]))
    fs = sorted(f for f in fs if any(o in f for o in "=+-"))
    texmath.prefetch(fs)
    prof = Profile(a.name, messy=(0.0, 0.0))
    page = prof.page(3, "ruled_cream")
    for eng in ("mathtext", "tex"):
        p1.formula.ENGINE = eng
        res[eng] = summary(gaps_from_rows(gen_rows(page.math, fs, 62.0)))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(res, open(a.out, "w"), indent=1)
    for k in ("=", "+", "-", "dd"):
        print(k, "  ".join(f"{src}: {res[src][k]['median']:.3f} [{res[src][k]['p25']:.2f}, {res[src][k]['p75']:.2f}] n={res[src][k]['n']}"
                           if k in res[src] else f"{src}: -" for src in ("real", "mathtext", "tex")))


if __name__ == "__main__":
    main()
