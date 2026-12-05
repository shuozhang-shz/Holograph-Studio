"""Does priming the Graves network with a writer's ink make unseen symbols look like
that writer's? A writer-identification test.

For each MathWriting ink with enough annotated symbol kinds, its symbols are split in
half. The reference half (strokes kept in their original positions, labels in reading
order) primes the network, which then writes each held-out symbol. Among all samples of
that symbol in MathWriting (about 30 writers), the writer's own real one is ranked by
distance to the generated one; 0 = it is the nearest, 1 = the farthest. Controls:
  * other   priming with a different writer's reference half
  * none    no priming
  * default the consistent default hand (p1.select_symbols), as used by p1.formula
A random guess scores 0.5 on average. Two ways to use the primed network are scored:
  *_gen   the generated symbol itself (first legible of --tries samples)
  *_ret   primed retrieval: the generated samples only probe the style; the output is
          the legible real sample (from other writers) nearest to them

  python -m p1.prime_eval --graves runs/mw_base/best.pt --data data/mw_graves.pkl
"""
import argparse
import json
import pickle
import random
import warnings

import numpy as np
import torch

from graves.data import ink_to_offsets, tokenize
from graves.ink import to_strokes
from graves.model import GravesSynthesis, sample
from recog.model import Recognizer
from recog.render import render
from .imitate import NO_SLANT, by_writer


def points(strokes, n=96):
    """Resample a symbol to n points along its strokes, centred, scaled by its height
    (aspect ratio kept, since it is part of a writer's style)."""
    segs = [np.asarray(s, float) for s in strokes if len(s) >= 1]
    p = np.concatenate(segs)
    lo, hi = p.min(0), p.max(0)
    h = max(hi[1] - lo[1], (hi[0] - lo[0]) * 0.25, 1e-6)
    out = []
    lens = [max(np.linalg.norm(np.diff(s, axis=0), axis=1).sum(), 1e-6) if len(s) > 1 else 1e-6 for s in segs]
    tot = sum(lens)
    for s, L in zip(segs, lens):
        k = max(2, int(round(n * L / tot)))
        if len(s) == 1:
            out.append(np.repeat(s, k, 0))
            continue
        d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(s, axis=0), axis=1))])
        t = np.linspace(0, d[-1], k)
        out.append(np.stack([np.interp(t, d, s[:, 0]), np.interp(t, d, s[:, 1])], 1))
    q = np.concatenate(out)
    return (q - (lo + hi) / 2) / h


def chamfer(a, b):
    d = np.linalg.norm(a[:, None] - b[None], axis=2)
    return d.min(1).mean() + d.min(0).mean()


def prime_of(own, labels, std, step, vocab_index):
    """Reference symbols in reading order as one primed ink: (ids, normalized seq)."""
    items = []
    for lab in labels:
        for r in own[lab][:1]:
            p = np.concatenate(r["strokes"])
            items.append((p[:, 0].min(), lab, r["strokes"]))
    items.sort(key=lambda t: t[0])
    ids = [vocab_index.get(t, 1) for _, lab, _ in items for t in tokenize(lab)]
    strokes = [s for _, _, st in items for s in st]
    seq = ink_to_offsets(strokes, step)
    seq[:, :2] /= std
    return ids, seq


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graves", default="runs/mw_base/best.pt")
    ap.add_argument("--data", default="data/mw_graves.pkl")
    ap.add_argument("--features", default="data/p1/mw_features.pkl")
    ap.add_argument("--symbols", default="data/p1/mw_symbols_all.pkl")
    ap.add_argument("--recog", default="runs/recog_mw/best.pt")
    ap.add_argument("--min-labels", type=int, default=6)
    ap.add_argument("--bias", type=float, default=1.0)
    ap.add_argument("--tries", type=int, default=4,
                    help="samples per symbol: all serve as style probes, the first legible one is the output")
    ap.add_argument("--limit", type=int, default=0, help="only the first N writers (smoke tests)")
    ap.add_argument("--out", default="runs/p1/prime_eval.json")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    warnings.filterwarnings("ignore")

    data = pickle.load(open(args.data, "rb"))
    std, step = data["std"], data["step"]
    vi = {t: i for i, t in enumerate(data["vocab"])}
    g = torch.load(args.graves, map_location=args.device, weights_only=False)
    a = g["args"]
    model = GravesSynthesis(len(g["vocab"]), a["hidden"], a["layers"], a["n_window"], a["n_mix"]).to(args.device)
    model.load_state_dict(g["model"])
    rk = torch.load(args.recog, map_location=args.device, weights_only=False)
    recog = Recognizer(len(rk["vocab"]) + 2).to(args.device)
    recog.load_state_dict(rk["model"])
    recog.eval()
    feats = pickle.load(open(args.features, "rb"))
    default = pickle.load(open(args.symbols, "rb"))
    writers = {s: o for s, o in by_writer(feats).items() if len([l for l in o if l not in NO_SLANT]) >= args.min_labels}
    srcs = sorted(writers)
    rng = random.Random(0)
    torch.manual_seed(0)

    def legible(strokes, label):
        p = np.concatenate(strokes)
        k = 1.5 / max((p.max(0) - p.min(0)).max(), 1e-6)
        im = render([(s - p.min(0)) * k for s in strokes], None)
        H, W = -(-im.shape[0] // 16) * 16, -(-im.shape[1] // 16) * 16
        x = torch.zeros(1, 1, H, W)
        x[0, 0, :im.shape[0], :im.shape[1]] = torch.from_numpy(im).float() / 255
        m = torch.ones(1, H, W, dtype=torch.bool)
        m[0, :im.shape[0], :im.shape[1]] = False
        pred = recog.greedy(x.to(args.device), m.to(args.device), max_len=8)[0]
        want = [vi.get(t, -1) for t in tokenize(label)]
        alt = [vi.get(t.swapcase(), -1) for t in tokenize(label)] if label.isalpha() else want
        return pred in (want, alt)

    def generate(label, prime):
        """--tries samples; returns all of them and the first legible one (or the first)."""
        ids = [vi.get(t, 1) for t in tokenize(label)]
        outs, pick, ok = [], None, False
        for _ in range(args.tries):
            seq, _ = sample(model, ids, bias=args.bias, device=args.device, prime=prime, max_steps=400)
            st = [s for s in to_strokes(seq, std) if len(s)]
            if not st:
                continue
            outs.append(st)
            if not ok and legible(st, label):
                pick, ok = st, True
        return outs, (pick or (outs[0] if outs else None)), ok

    items = []
    for n_w, src in enumerate(srcs[: args.limit or None]):
        own = writers[src]
        labels = [l for l in own if l not in NO_SLANT]
        rng.shuffle(labels)
        ref, held = labels[: len(labels) // 2], labels[len(labels) // 2:]
        other_src = rng.choice([s for s in srcs if s != src])
        o_own = writers[other_src]
        o_labels = [l for l in o_own if l not in NO_SLANT][: len(ref)]
        primes = {"own": prime_of(own, ref, std, step, vi), "other": prime_of(o_own, o_labels, std, step, vi),
                  "none": None}
        for lab in held:
            pool = feats[lab]
            cand = [points(r["strokes"]) for r in pool]
            truth = [i for i, r in enumerate(pool) if r["src"] == src]
            if not truth or len(pool) < 5:
                continue
            # real samples the imitation may use: legible, and not this writer's own
            usable = [i for i, r in enumerate(pool) if r["src"] != src and r["legible"]] or \
                     [i for i, r in enumerate(pool) if r["src"] != src]

            def rank_of(q):
                d = np.array([chamfer(q, c) for c in cand])
                order = list(np.argsort(d))
                return float(np.mean([order.index(t) for t in truth]) / (len(pool) - 1))

            rec = {"writer": src, "label": lab}
            for name, pr in primes.items():
                outs, pick, ok = generate(lab, pr)
                if pick is None:
                    break
                probes = [points(o) for o in outs]
                # primed retrieval: the usable real sample nearest to the primed probes
                near = min(usable, key=lambda i: np.mean([chamfer(cand[i], p) for p in probes]))
                rec[name + "_gen"] = rank_of(points(pick))
                rec[name + "_ret"] = rank_of(cand[near])
                rec[name + "_legible"] = ok
            else:
                dflt = default.get(lab)
                if dflt:
                    rec["default"] = float(np.mean([rank_of(points(s)) for s in dflt]))
                    items.append(rec)
        if items:
            keys = ["own_gen", "own_ret", "other_ret", "none_ret", "default"]
            print(f"writer {n_w + 1}/{len(srcs)}  " + "  ".join(f"{k} {np.mean([r[k] for r in items]):.3f}"
                                                              for k in keys), flush=True)

    keys = [k for k in items[0] if k.endswith(("_gen", "_ret")) or k == "default"]
    res = {"n": len(items), "conditions": {}}
    for k in keys:
        v = np.array([r[k] for r in items])
        res["conditions"][k] = {"mean_rank": float(v.mean()), "share_top_quarter": float((v <= 0.25).mean())}
    for k in ("own", "other", "none"):
        res["conditions"][k + "_gen"]["legible"] = float(np.mean([r[k + "_legible"] for r in items]))
    # paired bootstrap over held-out symbols: is own priming really closer?
    boot = np.random.default_rng(0)
    res["paired"] = {}
    for a, b in (("own_gen", "other_gen"), ("own_gen", "none_gen"), ("own_ret", "other_ret"),
                 ("own_ret", "none_ret"), ("own_ret", "default"), ("own_gen", "default")):
        d = np.array([r[a] - r[b] for r in items])
        bs = [d[boot.integers(0, len(d), len(d))].mean() for _ in range(5000)]
        res["paired"][f"{a} - {b}"] = {"mean": float(d.mean()), "ci95": [float(np.percentile(bs, 2.5)),
                                                                          float(np.percentile(bs, 97.5))]}
    res["items"] = items
    print(json.dumps({k: v for k, v in res.items() if k != "items"}, indent=1))
    json.dump(res, open(args.out, "w"), indent=1)


if __name__ == "__main__":
    main()
