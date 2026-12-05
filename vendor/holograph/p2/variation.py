"""P2: within-character variation of digits on a composed page, against real handwriting.

A user's kit has few digits (median 12 over 10 classes), so on the A32 page (about 150 digits) the
same kit glyph is reused many times. Real writers never write the same digit twice identically.

For each of the 60 users and each digit-source condition, one A32 page is composed and its digits
are compared:
  variation  mean chamfer distance between two instances of the same digit class on the page
             (box-normalised, aspect kept: p1.prime_eval.points), against the same quantity for the
             user's real held-out digits ("real") and for two different real writers ("between").
  copies     fraction of same-class pairs that come from the same source glyph.
  identity   for each user, page digits against every user's real held-out digits of the same
             class (mean over instances of the nearest-instance chamfer): rank of the true user
             among the users with that class (0 = best, 0.5 = random).

  python -m p2.variation          # -> runs/p2/variation.json
"""
import argparse
import json
import multiprocessing as mp
import pickle
from collections import defaultdict
from itertools import combinations

import numpy as np

CONDITIONS = {
    "p1v3": ("p1v3", {}),
    "own": ("p2", {"warp_amp": 0.0, "warp_pool": False}),
    "own_pool": ("p2", {}),
    "own_warp03": ("p2", {"warp_amp": 0.03, "warp_pool": False}),
    "own_warp06": ("p2", {"warp_amp": 0.06, "warp_pool": False}),
    "mix": ("p2", {"digit_mode": "mix", "warp_amp": 0.0, "warp_pool": False}),
    "mix_warp03": ("p2", {"digit_mode": "mix", "warp_amp": 0.03, "warp_pool": False}),
    "sdt": ("p2", {"digit_mode": "sdt", "warp_pool": False}),
}
MAX_PER_CLASS = 8


def _pts(strokes):
    from p1.prime_eval import points
    return points(strokes, 64)


def _pair_stats(items):
    """items: [(ch, pts, src)] -> (list of same-class pair distances, list of same-source flags)"""
    from p1.prime_eval import chamfer
    by = defaultdict(list)
    for ch, p, s in items:
        if len(by[ch]) < MAX_PER_CLASS:
            by[ch].append((p, s))
    d, same = [], []
    for ch, v in by.items():
        for (a, sa), (b, sb) in combinations(v, 2):
            d.append(chamfer(a, b))
            same.append(sa is not None and sa == sb)
    return d, same


def _user(w):
    from p2.page import compose
    users = pickle.load(open("data/p2/users.pkl", "rb"))
    gen = pickle.load(open("data/p2/gen.pkl", "rb"))
    mw = pickle.load(open("data/p1/mw_symbols_sel.pkl", "rb"))
    out = {}
    for name, (mode, kw) in CONDITIONS.items():
        gl = compose(users[w], gen[w], mw, mode, seed=int(w[1:]), **kw)
        items = [(g["ch"], _pts(g["strokes"]), g["src"]) for g in gl if g["kind"] == "digit"]
        d, same = _pair_stats(items)
        out[name] = {"d": d, "same": same, "items": [(c, p) for c, p, _ in items]}
    real = [(c, _pts(s), None) for c, s in users[w]["held_digits"]]
    d, _ = _pair_stats(real)
    out["real"] = {"d": d, "items": [(c, p) for c, p, _ in real]}
    return w, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=12)
    ap.add_argument("--out", default="runs/p2/variation.json")
    args = ap.parse_args()
    from p1.prime_eval import chamfer
    users = pickle.load(open("data/p2/users.pkl", "rb"))
    ws = sorted(users)
    with mp.get_context("spawn").Pool(args.procs) as pool:
        res = dict(pool.map(_user, ws))
    rng = np.random.default_rng(0)
    out = {"variation": {}, "copies": {}, "identity": {}}
    real_d = np.concatenate([res[w]["real"]["d"] for w in ws if res[w]["real"]["d"]])
    out["variation"]["real"] = {"mean": float(real_d.mean()), "n_pairs": len(real_d)}
    # between writers: same class, different users' real digits
    pool_by = defaultdict(list)
    for w in ws:
        for c, p in res[w]["real"]["items"]:
            pool_by[c].append((w, p))
    bd = []
    for _ in range(3000):
        c = list(pool_by)[rng.integers(len(pool_by))]
        v = pool_by[c]
        i, j = rng.integers(len(v), size=2)
        if v[i][0] != v[j][0]:
            bd.append(chamfer(v[i][1], v[j][1]))
    out["variation"]["between_writers"] = {"mean": float(np.mean(bd)), "n_pairs": len(bd)}
    for name in CONDITIONS:
        d = np.concatenate([res[w][name]["d"] for w in ws if res[w][name]["d"]])
        s = np.concatenate([res[w][name]["same"] for w in ws if res[w][name]["same"]])
        out["variation"][name] = {"mean": float(d.mean()), "mean_distinct_source": float(d[~s].mean()) if (~s).any() else None,
                                  "n_pairs": len(d)}
        out["copies"][name] = float(s.mean())
    # identity
    real_sets = {w: defaultdict(list) for w in ws}
    for w in ws:
        for c, p in res[w]["real"]["items"]:
            real_sets[w][c].append(p)
    for name in CONDITIONS:
        ranks = []
        for w in ws:
            items = [(c, p) for c, p in res[w][name]["items"] if real_sets[w].get(c)]
            if len(items) < 3:
                continue
            cand = [v for v in ws if any(real_sets[v].get(c) for c, _ in items)]
            score = {}
            for v in cand:
                ds = [min(chamfer(p, q) for q in real_sets[v][c]) for c, p in items[:40] if real_sets[v].get(c)]
                if len(ds) >= 3:
                    score[v] = float(np.mean(ds))
            if w not in score or len(score) < 10:
                continue
            others = [s for v, s in score.items() if v != w]
            ranks.append(float(np.mean([s < score[w] for s in others])))
        out["identity"][name] = {"rank": float(np.mean(ranks)), "n_users": len(ranks),
                                 "ci95": [float(np.percentile([np.mean(rng.choice(ranks, len(ranks))) for _ in range(1000)], q))
                                          for q in (2.5, 97.5)]}
    print(json.dumps(out, indent=1))
    json.dump(out, open(args.out, "w"), indent=1)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
