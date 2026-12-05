"""Does writing with a person's own samples look like that person? A writer-
identification test for symbols the person has written (the glyph sheet situation).

Many MathWriting inks contain the same symbol more than once. For each such occurrence,
the writer's other occurrences of that symbol play the glyph sheet; the imitation is
one of them, drawn the way p1.formula draws it (picked at random). Among all writers'
samples of that symbol, the held-out occurrence is ranked by distance to the imitation
(0 = nearest, 1 = farthest, random 0.5). Controls: the default hand, and imitating a
different writer who also wrote the symbol twice or more.

  python -m p1.seen_eval
"""
import argparse
import json
import random
from collections import defaultdict

import numpy as np

from .imitate import by_writer
from .prime_eval import chamfer, points


def main():
    import pickle
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default="data/p1/mw_features.pkl")
    ap.add_argument("--symbols", default="data/p1/mw_symbols_all.pkl")
    ap.add_argument("--out", default="runs/p1/seen_eval.json")
    args = ap.parse_args()
    feats = pickle.load(open(args.features, "rb"))
    default = pickle.load(open(args.symbols, "rb"))
    writers = by_writer(feats)
    rng = random.Random(0)
    repeated = defaultdict(list)                  # label -> writers with >= 2 occurrences
    for src, own in writers.items():
        for lab, rows in own.items():
            if len(rows) >= 2:
                repeated[lab].append(src)

    res = defaultdict(list)
    per_label = defaultdict(list)
    for lab, srcs in repeated.items():
        pool = feats[lab]
        cand = [points(r["strokes"]) for r in pool]
        for src in srcs:
            idx = [i for i, r in enumerate(pool) if r["src"] == src]
            for t in idx:
                sheet = [i for i in idx if i != t]
                # candidates: everyone's samples except the writer's sheet ones (the
                # imitation's own source must not be counted as a match for the truth)
                keep = [i for i in range(len(pool)) if i not in sheet]
                if len(keep) < 5:
                    continue

                def rank(q):
                    d = {i: chamfer(q, cand[i]) for i in keep}
                    order = sorted(keep, key=d.get)
                    return order.index(t) / (len(keep) - 1)

                res["own"].append(rank(cand[rng.choice(sheet)]))
                if lab in default:
                    res["default"].append(rank(points(rng.choice(default[lab]))))
                others = [s for s in srcs if s != src]
                if others:
                    o = rng.choice(others)
                    oi = [i for i, r in enumerate(pool) if r["src"] == o]
                    res["other_writer"].append(rank(cand[rng.choice(oi)]))
                per_label[lab].append(res["own"][-1])
    out = {k: {"n": len(v), "mean_rank": float(np.mean(v)), "share_nearest_tenth": float(np.mean(np.array(v) <= 0.1)),
               "share_top_quarter": float(np.mean(np.array(v) <= 0.25))} for k, v in res.items()}
    boot = np.random.default_rng(0)
    v = np.array(res["own"])
    bs = [v[boot.integers(0, len(v), len(v))].mean() for _ in range(5000)]
    out["own"]["mean_rank_ci95"] = [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]
    out["labels"] = len(per_label)
    out["writers"] = len({s for ss in repeated.values() for s in ss})
    print(json.dumps(out, indent=1))
    json.dump(out, open(args.out, "w"), indent=1)


if __name__ == "__main__":
    main()
