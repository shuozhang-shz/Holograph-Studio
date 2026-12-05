"""P6 pass line "every glyph where TeX put it": compare the handwritten formula with its TeX layout.

  python -m p6.check --name me_auto --docs tests/courses/*.md --out runs/p6/check.json

The formula writer (p1.formula.Writer) records each drawn glyph's ink box next to the TeX box it
was fitted into (before the formula's slant). For every pair of glyphs that TeX sets clearly apart
  * side by side (boxes overlap vertically, a horizontal gap > 0.05 em): left of / right of
  * one above the other (boxes overlap horizontally, a vertical gap > 0.05 em): fraction parts,
    limits, scripts over and under
the handwriting must keep the order (centres). Also counted: collisions, two drawn glyphs whose
boxes overlap by more than 30% of the smaller one where TeX kept them apart.
Run at the person's own irregularity (messy 1) and tidy (messy 0); structure errors that appear
only at messy 1 come from the irregularity model, the rest from fitting.
"""
import argparse
import collections
import json
import os

import numpy as np


def inter(a, b):
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def area(a):
    return max(a[2] - a[0], 1e-6) * max(a[3] - a[1], 1e-6)


def check(boxes, em):
    pairs = viol = coll = 0
    bad = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            ti, tj = boxes[i]["tex_box"], boxes[j]["tex_box"]
            di, dj = boxes[i]["box"], boxes[j]["box"]
            hgap = max(tj[0] - ti[2], ti[0] - tj[2])
            vgap = max(tj[1] - ti[3], ti[1] - tj[3])
            vov = min(ti[3], tj[3]) - max(ti[1], tj[1])
            hov = min(ti[2], tj[2]) - max(ti[0], tj[0])
            cdi = ((di[0] + di[2]) / 2, (di[1] + di[3]) / 2)
            cdj = ((dj[0] + dj[2]) / 2, (dj[1] + dj[3]) / 2)
            cti = ((ti[0] + ti[2]) / 2, (ti[1] + ti[3]) / 2)
            ctj = ((tj[0] + tj[2]) / 2, (tj[1] + tj[3]) / 2)
            if hgap > 0.05 * em and vov > 0:
                pairs += 1
                if (cti[0] < ctj[0]) != (cdi[0] < cdj[0]):
                    viol += 1
                    bad.append(("lr", boxes[i]["label"], boxes[j]["label"]))
            elif vgap > 0.05 * em and hov > 0:
                pairs += 1
                if (cti[1] < ctj[1]) != (cdi[1] < cdj[1]):
                    viol += 1
                    bad.append(("ud", boxes[i]["label"], boxes[j]["label"]))
            if inter(ti, tj) < 0.05 * min(area(ti), area(tj)) and inter(di, dj) > 0.3 * min(area(di), area(dj)):
                coll += 1
                bad.append(("hit", boxes[i]["label"], boxes[j]["label"]))
    return pairs, viol, coll, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--docs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reps", type=int, default=3, help="drafts per formula (the writer is random)")
    a = ap.parse_args()
    import p1.formula
    from p3.write import Profile, doc_formulas
    from p6 import texmath
    from p6.doc import parse_file
    p1.formula.ENGINE = "tex"
    fs = set()
    for d in a.docs:
        blocks, pre, _ = parse_file(d)
        fs |= {f for f in doc_formulas(blocks) if "\\ce" not in f or True}
    fs = sorted(fs)
    texmath.prefetch(fs)
    em = 62.0
    res = {}
    for messy in (0.0, 1.0):
        prof = Profile(a.name, messy=(messy, messy))
        page = prof.page(7, "ruled_cream")
        w = page.math
        tot = collections.Counter()
        worst = []
        kinds = collections.Counter()
        for f in fs:
            for r in range(a.reps):
                w.rng.seed(1000 * r + len(f))
                try:
                    w.strokes(page.hand_tex(f), em=em)
                except Exception as e:
                    tot["fail"] += 1
                    continue
                p_, v, c, bad = check(w.last_boxes, em)
                tot["formulas"] += 1
                tot["pairs"] += p_
                tot["viol"] += v
                tot["coll"] += c
                tot["formulas_with_problem"] += int(v + c > 0)
                for b in bad:
                    kinds[b[0]] += 1
                if v + c:
                    worst.append((v + c, f, bad[:4]))
        worst.sort(key=lambda x: -x[0])
        res[f"messy{messy:g}"] = {
            "formulas": tot["formulas"], "failed": tot["fail"], "pairs": tot["pairs"],
            "order_violations": tot["viol"], "order_violation_rate": tot["viol"] / max(tot["pairs"], 1),
            "collisions": tot["coll"], "formulas_with_problem": tot["formulas_with_problem"],
            "share_formulas_with_problem": tot["formulas_with_problem"] / max(tot["formulas"], 1),
            "by_kind": dict(kinds), "worst": [{"n": n, "latex": f, "pairs": b} for n, f, b in worst[:25]]}
        r_ = res[f"messy{messy:g}"]
        print(f"messy {messy:g}: {r_['formulas']} drafts, order violations {r_['order_violations']}/{r_['pairs']} "
              f"({100 * r_['order_violation_rate']:.2f}%), collisions {r_['collisions']}, drafts with a problem "
              f"{100 * r_['share_formulas_with_problem']:.1f}%  {dict(kinds)}", flush=True)
        for x in worst[:8]:
            print("   ", x[0], x[1][:90], x[2][:3])
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(res, open(a.out, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
