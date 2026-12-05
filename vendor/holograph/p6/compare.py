"""P6 checks: the TeX layout against the P5 mathtext layout, and which glyphs have handwriting.

  python -m p6.compare --name me_auto --docs p3/samples/*.md tests/courses/*.md --out runs/p6/compare.json

For every formula of the documents (in the forms the writer asks for):
  * TeX and mathtext both lay it out: width and height ratio, glyph count
  * glyph coverage under TeX: every glyph's handwriting label in the person's formula pool
    (p1.formula.Writer map) or missing; missing code points are listed with their counts
"""
import argparse
import collections
import json
import os

import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--docs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import p1.formula as F
    from p3.write import Profile, doc_formulas
    from p6 import texmath
    from p6.doc import parse_file
    prof = Profile(a.name)
    page = prof.page(1, "ruled_cream")
    w = page.math
    per_doc, allf = {}, set()
    for d in a.docs:
        blocks, pre, warn = parse_file(d)
        fs = doc_formulas(blocks)
        per_doc[d] = fs
        allf |= set(fs)
    allf = sorted(allf)
    texmath.prefetch(allf)
    em = 62
    rw, rh, nd, errs, miss, nglyph = [], [], 0, [], collections.Counter(), 0
    miss_docs = collections.defaultdict(set)
    for s in allf:
        e = texmath.default().entry(s)
        if "error" in e:
            errs.append({"latex": s, "error": e["error"][:200]})
            continue
        gt, rt = texmath.layout(s, em)
        for g in gt:
            nglyph += 1
            lab = w.map.get(g["cp"])
            if (lab is None or lab not in w.pool) and g.get("alt_cp"):
                lab = w.map.get(g["alt_cp"])
            if lab is None or lab not in w.pool:
                miss[chr(g["cp"])] += 1
                for d, fs in per_doc.items():
                    if s in fs:
                        miss_docs[chr(g["cp"])].add(os.path.basename(d))
        try:
            gm, rm = F.layout_any_mathtext(s, em)
        except Exception:
            nd += 1
            continue
        et, emt = F.extent(gt, rt), F.extent(gm, rm)
        if et and emt and emt[2] > emt[0]:
            rw.append((et[2] - et[0]) / (emt[2] - emt[0]))
            rh.append((et[3] - et[1]) / (emt[3] - emt[1]))
    res = {
        "formulas": len(allf), "tex_errors": errs, "mathtext_cannot": nd,
        "width_tex_over_mathtext": {"median": float(np.median(rw)), "p10": float(np.percentile(rw, 10)), "p90": float(np.percentile(rw, 90))},
        "height_tex_over_mathtext": {"median": float(np.median(rh)), "p10": float(np.percentile(rh, 10)), "p90": float(np.percentile(rh, 90))},
        "glyphs": nglyph, "glyphs_missing": sum(miss.values()),
        "missing": {k: {"n": v, "docs": sorted(miss_docs[k]), "cp": hex(ord(k))} for k, v in miss.most_common()},
    }
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(res, open(a.out, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "missing"}, ensure_ascii=False, indent=1))
    print("missing:", " ".join(f"{k}({v['n']})" for k, v in res["missing"].items()))


if __name__ == "__main__":
    main()
