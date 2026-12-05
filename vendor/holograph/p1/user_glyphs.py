"""Write formulas in a person's own handwriting from their glyph sheet.

The glyph sheet artifact (glyphsheet/index.html) stores one document per symbol in its
"glyphs" collection: {"label", "samples": [{"strokes": [[[x, y, t], ...], ...]}]} with
x, y in units of the writing box (0..1, y down). Export it with ArtifactData `list`
and `out_dir`, then:

  python -m p1.user_glyphs --glyphs data/p1/user_export/glyphs --out runs/p1/mine.png \\
      "x=\\frac{-b\\pm\\sqrt{b^{2}-4ac}}{2a}" ...

Every symbol the person wrote is drawn from their own samples; any other symbol falls
back to the default hand, and the sheet says how many symbols were the person's own.
"""
import argparse
import glob
import json
import os
import pickle

import numpy as np

from .formula import Writer, draw, sheet


def load(folder):
    """{label: [strokes, ...]} from the exported documents; strokes are (N, 2) arrays."""
    pool = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        doc = json.load(open(path))
        doc = doc.get("data", doc) if "label" not in doc else doc
        label, samples = doc.get("label"), doc.get("samples") or []
        out = []
        for s in samples:
            strokes = [np.asarray([[p[0] * 100.0, p[1] * 100.0] for p in st], np.float64)
                       for st in s.get("strokes", []) if len(st)]
            if strokes:
                out.append(strokes)
        if label and out:
            pool[label] = out
    return pool


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glyphs", required=True, help="folder of exported glyph documents")
    ap.add_argument("--symbols", default="data/p1/mw_symbols_all.pkl", help="default hand for missing symbols")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n", type=int, default=1)
    ap.add_argument("latex", nargs="+")
    args = ap.parse_args()
    mine = load(args.glyphs)
    pool = dict(pickle.load(open(args.symbols, "rb")))
    pool.update(mine)
    print(f"{len(mine)} symbols from the glyph sheet ({sum(len(v) for v in mine.values())} samples)")
    w = Writer(pool, seed=args.seed, slant=0.0)
    rows, own, total = [], 0, 0
    for latex in args.latex:
        for k in range(args.n):
            strokes, missing = w.strokes(latex)
            used = w.last_labels
            n_own = sum(l in mine for l in used)
            own, total = own + n_own, total + len(used)
            gaps = sorted({l for l in used if l not in mine})
            cap = f"{latex}   [{n_own}/{len(used)} symbols in your hand" + (f"; default hand for {' '.join(gaps)}" if gaps else "") + "]"
            rows.append((cap, draw(strokes, seed=args.seed + k)))
    sheet(rows).save(args.out)
    print(f"wrote {args.out}; {own}/{total} symbols drawn from the glyph sheet")


if __name__ == "__main__":
    main()
