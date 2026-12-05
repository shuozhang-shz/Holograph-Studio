"""B3 follow-up: does a symbol the user writes on its own (the glyph sheet) look like the same
symbol in their natural writing?

The same CASIA writers wrote isolated symbols (OLHWDB1.x, one sample per class) and text pages
(OLHWDB2.x). For every occurrence of a class in a writer's text lines, the occurrence is compared
(chamfer on box-normalised points, aspect kept) with the writer's own isolated sample and with the
isolated samples of up to 300 other writers: rank of the own sample (0 = nearest, 0.5 = no
information). Digits are the reference: the glyph sheet already asks for them.

  python -m bench.b3_ops_transfer        # -> runs/b3/ops_transfer.json
"""
import argparse
import json
import multiprocessing as mp
import pickle
from collections import defaultdict

import numpy as np

CLASSES = list("()%:-") + list("0123456789")


def _job(args):
    c, occ, iso, seed = args
    from p1.prime_eval import chamfer, points
    rng = np.random.default_rng(seed)
    writers = sorted(iso)
    P = {w: points(iso[w], 64) for w in writers}
    ranks = []
    for w, strokes in occ:
        if w not in P:
            continue
        q = points(strokes, 64)
        others = [v for v in writers if v != w]
        if len(others) > 300:
            others = list(rng.choice(others, 300, replace=False))
        d_own = chamfer(q, P[w])
        d = np.array([chamfer(q, P[v]) for v in others])
        ranks.append((int(w), float((d < d_own).mean())))
    return c, ranks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=12)
    ap.add_argument("--max-occ", type=int, default=1500)
    ap.add_argument("--out", default="runs/b3/ops_transfer.json")
    args = ap.parse_args()
    from .b2_pot import Flat
    f = Flat()
    lab = np.array(f.labels)
    iso = defaultdict(dict)
    for c in CLASSES:
        for i in np.flatnonzero(lab == c):
            s = f.strokes(int(i))
            if s and sum(len(x) for x in s) >= 2:
                iso[c][int(f.writer[i])] = [np.asarray(x, np.float64)[:, :2] for x in s]
    rows = pickle.load(open("data/casia_text/chars_aligned.pkl", "rb"))
    pages = {(p["writer"], p["page"]): p for p in pickle.load(open("data/casia_text/pages.pkl", "rb"))}
    rng = np.random.default_rng(0)
    occ = defaultdict(list)
    for r in rows:
        if r["ch"] in iso and int(r["writer"]) in iso[r["ch"]]:
            occ[r["ch"]].append(r)
    jobs = []
    for c, rs in occ.items():
        if len(rs) > args.max_occ:
            rs = [rs[i] for i in rng.choice(len(rs), args.max_occ, replace=False)]
        items = []
        for r in rs:
            p = pages[(r["writer"], r["page"])]
            a, b = r["strokes"]
            st = [np.asarray(p["strokes"][t], np.float64)[:, :2] for t in p["lines"][r["line"]]["strokes"][a:b]]
            if st and sum(len(x) for x in st) >= 2:
                items.append((int(r["writer"]), st))
        jobs.append((c, items, iso[c], 0))
    with mp.get_context("spawn").Pool(args.procs) as pool:
        res = pool.map(_job, jobs)
    out = {}
    bs = np.random.default_rng(1)
    for c, ranks in sorted(res, key=lambda t: CLASSES.index(t[0])):
        if len(ranks) < 20:
            continue
        v = np.array([r for _, r in ranks])
        b = [v[bs.integers(0, len(v), len(v))].mean() for _ in range(1000)]
        out[c] = {"n": len(v), "writers": len({w for w, _ in ranks}), "rank": float(v.mean()),
                  "ci95": [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))]}
        print(f"{c}  n {len(v):5d}  rank {v.mean():.3f}  [{out[c]['ci95'][0]:.3f}, {out[c]['ci95'][1]:.3f}]", flush=True)
    dg = np.concatenate([[r for _, r in rk] for c, rk in res if c.isdigit()])
    out["_digits_pooled"] = {"n": len(dg), "rank": float(dg.mean())}
    print("digits pooled", dg.mean())
    json.dump(out, open(args.out, "w"), indent=1)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
