"""B3 (math symbols): which symbols must the user write, and which can use a default glyph
adjusted by the page-style vector?

mw     Personal shape per symbol, from MathWriting inks that contain a symbol twice or more (one
       ink = one writer). As p1.seen_eval: a held-out occurrence is ranked among every writer's
       samples of that symbol by chamfer distance to an imitation (0 = nearest, random 0.5).
       Imitations: another occurrence by the same writer ("own"), or a sample by a different
       writer who also repeated it ("other"). gap = other - own: how much a person's own way of
       writing this symbol is worth. Shapes are box-normalised, so this is shape, not size or position.
casia  Global features per symbol, from CASIA-OLHWDB1.x isolated characters, where the same 1020
       writers wrote each operator once: correlation, across writers, of the symbol's log height,
       log aspect and slant (standardised within the symbol) with the same writer's mean over
       Chinese characters and over digits. High = the page-style vector predicts it.

  python -m bench.b3_symbols mw
  python -m bench.b3_symbols casia
"""
import argparse
import json
import pickle
import random
from collections import defaultdict

import numpy as np

MATH = list("+-=()[]{}<>/|^*!") + list("±×÷∑∏∪∩∈√⊥∫≡≈≠≤≥∞∵∴∠∂∝∮⊙∥")


def mw(args):
    from p1.imitate import by_writer
    from p1.prime_eval import chamfer, points
    feats = pickle.load(open(args.features, "rb"))
    writers = by_writer(feats)
    rng = random.Random(0)
    repeated = defaultdict(list)
    for src, own in writers.items():
        for lab, rows in own.items():
            if len(rows) >= 2:
                repeated[lab].append(src)
    per = defaultdict(lambda: {"own": [], "other": []})
    for lab, srcs in repeated.items():
        if len(srcs) < 2:
            continue
        pool = feats[lab]
        cand = [points(r["strokes"]) for r in pool]
        by_src = defaultdict(list)
        for i, r in enumerate(pool):
            by_src[r["src"]].append(i)
        for src in srcs:
            idx = by_src[src]
            for t in idx:
                sheet = [i for i in idx if i != t]
                keep = [i for i in range(len(pool)) if i not in sheet]
                if len(keep) < 5:
                    continue

                def rank(q):
                    d = np.array([chamfer(q, cand[i]) for i in keep])
                    return float(np.searchsorted(np.sort(d), d[keep.index(t)]) / (len(keep) - 1))
                o = rng.choice([s for s in srcs if s != src])
                per[lab]["own"].append(rank(cand[rng.choice(sheet)]))
                per[lab]["other"].append(rank(cand[rng.choice(by_src[o])]))
    out = {}
    bs = np.random.default_rng(0)
    for lab, v in per.items():
        own, oth = np.array(v["own"]), np.array(v["other"])
        if len(own) < args.min_n:
            continue
        d = oth - own
        b = [d[bs.integers(0, len(d), len(d))].mean() for _ in range(1000)]
        out[lab] = {"n": len(own), "writers": len(repeated[lab]), "own": float(own.mean()), "other": float(oth.mean()),
                    "gap": float(d.mean()), "ci95": [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))]}
    for lab, e in sorted(out.items(), key=lambda kv: -kv[1]["gap"]):
        print(f"{lab:12s} n {e['n']:5d} own {e['own']:.3f} other {e['other']:.3f} gap {e['gap']:+.3f} "
              f"[{e['ci95'][0]:+.3f}, {e['ci95'][1]:+.3f}]")
    json.dump(out, open(args.out_mw, "w"), indent=1)
    print("wrote", args.out_mw)


def casia(args):
    from .b2_pot import Flat
    from .b2_text import char_features, kind
    f = Flat()
    lab = np.array(f.labels)
    W = f.writer
    want = set(MATH) | set("0123456789")
    rng = np.random.default_rng(0)
    rows = []
    for w in np.unique(W):
        idx = np.flatnonzero(W == w)
        zh = [i for i in idx if kind(lab[i]) == "cjk"]
        pick = [i for i in idx if lab[i] in want] + list(rng.choice(zh, min(300, len(zh)), replace=False))
        for i in pick:
            s = f.strokes(int(i))
            if not s or sum(len(x) for x in s) < 2:
                continue
            c = char_features(s)
            rows.append((int(w), lab[i], np.log(c["h"]), np.log(c["w"] / c["h"]), c["slant"]))
    W2 = np.array([r[0] for r in rows]); L = np.array([r[1] for r in rows])
    X = np.array([r[2:] for r in rows], float)
    Z = np.full_like(X, np.nan)
    for c in np.unique(L):
        m = L == c
        if m.sum() < 30:
            continue
        med = np.nanmedian(X[m], 0)
        mad = np.nanmedian(np.abs(X[m] - med), 0) * 1.4826 + 1e-9
        Z[m] = np.clip((X[m] - med) / mad, -5, 5)
    ws = np.unique(W2)
    K = np.array([kind(c) if c not in MATH else "math" for c in L])
    zh_m = np.array([np.nanmean(Z[(W2 == w) & (K == "cjk")], 0) for w in ws])
    dg_m = np.array([np.nanmean(Z[(W2 == w) & (K == "digit")], 0) for w in ws])
    wi = {w: i for i, w in enumerate(ws)}
    out = {}
    names = ["log_h", "log_aspect", "slant"]
    for c in MATH:
        m = L == c
        if m.sum() < 200:
            continue
        e = {"n_writers": int(m.sum())}
        ii = np.array([wi[w] for w in W2[m]])
        for j, n in enumerate(names):
            v = Z[m, j]
            for ref, M in (("zh", zh_m), ("digit", dg_m)):
                a, b = v, M[ii, j]
                ok = np.isfinite(a) & np.isfinite(b)
                e[f"r_{n}_{ref}"] = float(np.corrcoef(a[ok], b[ok])[0, 1]) if ok.sum() > 50 else None
        out[c] = e
        print(c, " ".join(f"{k} {v:+.2f}" for k, v in e.items() if k.startswith("r_") and v is not None))
    # reference: a single digit glyph vs the writer's Chinese mean (same noise level as one symbol)
    m = K == "digit"
    ii = np.array([wi[w] for w in W2[m]])
    ref = {}
    for j, n in enumerate(names):
        a, b = Z[m, j], zh_m[ii, j]
        ok = np.isfinite(a) & np.isfinite(b)
        ref[f"r_{n}_zh"] = float(np.corrcoef(a[ok], b[ok])[0, 1])
    out["_single_digit_reference"] = ref
    print("single digit glyph vs Chinese mean:", ref)
    json.dump(out, open(args.out_casia, "w"), indent=1)
    print("wrote", args.out_casia)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["mw", "casia"])
    ap.add_argument("--features", default="data/p1/mw_features.pkl")
    ap.add_argument("--min-n", type=int, default=40)
    ap.add_argument("--out-mw", default="runs/b3/symbols_mw.json")
    ap.add_argument("--out-casia", default="runs/b3/symbols_casia.json")
    args = ap.parse_args()
    import os
    os.makedirs("runs/b3", exist_ok=True)
    {"mw": mw, "casia": casia}[args.cmd](args)


if __name__ == "__main__":
    main()
