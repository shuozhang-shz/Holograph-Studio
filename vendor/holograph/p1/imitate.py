"""Imitate one writer's handwriting from a few of their symbols.

The writer's own symbols are used as they are wherever the formula needs them. With
--graves, every other symbol is chosen by primed retrieval: the Graves network, primed
with the writer's symbols, writes a few probes of it, and the legible real samples
nearest to the probes are used (tested in p1.prime_eval). Without it, other symbols
fall back to the consistent default hand (p1.select_symbols). p1.formula then lays out
and draws any formula with that pool.

The `holdout` command records why the fallback is not picked by style: choosing samples
whose slant and width-to-height deviate from the crowd the way this writer's do was
tested and is no better than random picks (2026-11-20, docs/log.md). With the dozen
symbols one MathWriting ink gives, those writer traits are not measurable; this needs a
learned style representation (P2) or more of the writer's own symbols (P3).

  # build features once
  python -m p1.imitate features --out data/p1/mw_features.pkl
  # hold-out test: imitate half of each writer's symbols from the other half
  python -m p1.imitate holdout
  # sheet: a writer's real formula next to new formulas in their style
  python -m p1.imitate demo --src 51486ff88b789d6d --out runs/p1/imitate.png "..."
"""
import argparse
import math
import os
import pickle
import random
import warnings
from collections import defaultdict

import numpy as np

from metrics.style import slant
from recog.render import render

NO_SLANT = {"=", "+", "-", ".", ",", ":", "\\cdot", "\\{", "\\}", "(", ")", "[", "]", "|"}


def normalized(strokes):
    p = np.concatenate(strokes)
    lo, hi = p.min(0), p.max(0)
    k = 1.5 / max((hi - lo).max(), 1e-6)
    return [(s - lo) * k for s in strokes]


def features(args):
    """Per sample: slant, log aspect ratio, legibility (does the recognizer read it as
    its label on its own)."""
    import torch
    from recog.model import Recognizer
    mw = pickle.load(open(args.mw, "rb"))
    ck = torch.load(args.recog, map_location=args.device, weights_only=False)
    index = {t: i for i, t in enumerate(ck["vocab"])}
    model = Recognizer(len(ck["vocab"]) + 2).to(args.device)
    model.load_state_dict(ck["model"])
    model.eval()
    out = {}
    for label, items in mw.items():
        imgs = [render(normalized(it["strokes"]), None) for it in items]
        H = -(-max(i.shape[0] for i in imgs) // 16) * 16
        W = -(-max(i.shape[1] for i in imgs) // 16) * 16
        x = torch.zeros(len(imgs), 1, H, W)
        m = torch.ones(len(imgs), H, W, dtype=torch.bool)
        for b, im in enumerate(imgs):
            x[b, 0, :im.shape[0], :im.shape[1]] = torch.from_numpy(im).float() / 255
            m[b, :im.shape[0], :im.shape[1]] = False
        preds = model.greedy(x.to(args.device), m.to(args.device), max_len=6)
        accept = {index.get(label, -1), index.get(label.swapcase(), -1)} if label.isalpha() else {index.get(label, -1)}
        rows = []
        for it, im, p in zip(items, imgs, preds):
            pts = np.concatenate(it["strokes"])
            w, h = np.ptp(pts, axis=0)
            rows.append({"src": it["src"], "strokes": it["strokes"],
                         "slant": np.nan if label in NO_SLANT else slant(render(normalized(it["strokes"]), None, pen=3.0) > 128),
                         "aspect": math.log((w + 1e-3) / (h + 1e-3)),
                         "legible": len(p) == 1 and p[0] in accept})
        out[label] = rows
        print(f"{label:14s} {len(rows):3d} samples, {sum(r['legible'] for r in rows):3d} legible", flush=True)
    pickle.dump(out, open(args.out, "wb"))
    print("wrote", args.out)


class Style:
    """How a writer deviates from the crowd, measured on the symbols they wrote."""

    def __init__(self, feats):
        self.feats = feats
        self.med = {lab: {k: np.nanmedian([r[k] for r in rows]) if rows else np.nan for k in ("slant", "aspect")}
                    for lab, rows in feats.items()}

    def deviation(self, label, row):
        m = self.med[label]
        return np.array([row["slant"] - m["slant"], row["aspect"] - m["aspect"]])

    def of_writer(self, own):
        """own: {label: [rows]} -> mean deviation (slant deg, log aspect)."""
        devs = np.array([self.deviation(lab, r) for lab, rows in own.items() for r in rows])
        if len(devs) == 0:
            return np.zeros(2)
        return np.array([np.nanmean(devs[:, 0]) if np.isfinite(devs[:, 0]).any() else 0.0,
                         np.nanmean(devs[:, 1])])

    def pick(self, label, target, k=3, exclude=None, rng=None):
        """k samples of label whose deviation is closest to target; legible ones only
        when there are enough of them."""
        rows = [r for r in self.feats[label] if r["src"] != exclude]
        leg = [r for r in rows if r["legible"]]
        if len(leg) >= k:
            rows = leg
        if rng is not None:                      # random baseline for the hold-out test
            return rng.sample(rows, min(k, len(rows)))
        scale = np.array([8.0, 0.25])             # degrees of slant ~ 0.25 in log aspect
        def dist(r):
            d = (self.deviation(label, r) - target) / scale
            return float(np.nansum(d ** 2))
        return sorted(rows, key=dist)[:k]

    def pool(self, own, k=3):
        """Writing pool for p1.formula: own symbols where the writer has them, picked
        ones elsewhere."""
        src = next(iter(r["src"] for rows in own.values() for r in rows), None)
        target = self.of_writer(own)
        out = {}
        for label in self.feats:
            rows = own.get(label) or self.pick(label, target, k, exclude=src)
            if rows:
                out[label] = [r["strokes"] for r in rows]
        return out, target


def by_writer(feats):
    w = defaultdict(lambda: defaultdict(list))
    for label, rows in feats.items():
        for r in rows:
            w[r["src"]][label].append(r)
    return w


def holdout(args):
    """For writers with at least --min-labels distinct symbols: keep half of their labels
    as reference, imitate the other half, and compare each picked sample's style
    deviation with the writer's real sample of that symbol. Baseline: random picks."""
    feats = pickle.load(open(args.features, "rb"))
    st = Style(feats)
    rng = random.Random(0)
    err_pick, err_rand, err_none, n_writers = [], [], [], 0
    for src, own in by_writer(feats).items():
        labels = [l for l in own if l not in NO_SLANT]
        if len(labels) < args.min_labels:
            continue
        n_writers += 1
        rng.shuffle(labels)
        ref = {l: own[l] for l in labels[: len(labels) // 2]}
        target = st.of_writer(ref)
        for l in labels[len(labels) // 2:]:
            truth = np.nanmean([st.deviation(l, r) for r in own[l]], axis=0)
            pick = np.nanmean([st.deviation(l, r) for r in st.pick(l, target, 3, exclude=src)], axis=0)
            rand = np.nanmean([st.deviation(l, r) for r in st.pick(l, target, 3, exclude=src, rng=rng)], axis=0)
            err_pick.append(np.abs(pick - truth))
            err_rand.append(np.abs(rand - truth))
            err_none.append(np.abs(truth))                 # the crowd median itself
    p, r, z = (np.nanmean(np.array(e), axis=0) for e in (err_pick, err_rand, err_none))
    print(f"{n_writers} writers with >= {args.min_labels} slanted symbol kinds, {len(err_pick)} held-out symbols")
    print(f"mean |style error| vs the writer's real symbol    slant deg   log aspect")
    print(f"  imitation (picked by writer's style)            {p[0]:8.2f}   {p[1]:9.3f}")
    print(f"  random samples                                  {r[0]:8.2f}   {r[1]:9.3f}")
    print(f"  crowd median sample                             {z[0]:8.2f}   {z[1]:9.3f}")


def demo(args):
    from PIL import Image
    from .formula import Writer, draw, sheet
    from .mw_symbols import traces
    feats = pickle.load(open(args.features, "rb"))
    own = by_writer(feats)[args.src]
    default = pickle.load(open(args.symbols, "rb"))
    pool = dict(default)
    pool.update({lab: [r["strokes"] for r in rows] for lab, rows in own.items()})
    print(f"writer {args.src}: own symbols {sorted(own)}")
    primed = set()
    if args.graves:
        # symbols the formulas need that this writer never wrote: let the network, primed
        # with everything the writer did write, probe their style, and take the legible
        # real samples nearest to the probes
        probe = Writer(dict(default), seed=args.seed)
        needed = set()
        for latex in args.latex:
            probe.strokes(latex)
            needed |= set(probe.last_labels)
        needed -= set(own)
        pool.update(primed_symbols(own, sorted(needed), feats, args))
        primed = needed
        print(f"primed retrieval for {sorted(needed)}")
    rows = []
    for split in ("train", "valid", "test"):
        path = os.path.join(args.root, split, args.src + ".inkml")
        if os.path.exists(path):
            import xml.etree.ElementTree as ET
            label = [a.text for a in ET.parse(path).getroot()
                     if a.tag.endswith("annotation") and a.get("type") == "normalizedLabel"]
            ink = [t for t in traces(path) if t is not None]
            p = np.concatenate(ink)
            k = 62 * 0.66 / np.median([np.ptp(s[:, 1]) for s in ink if np.ptp(s[:, 1]) > 0]) / 1.4
            rows.append((f"REAL ink of this writer: {label[0] if label else ''}", draw([(s - p.min(0)) * k for s in ink])))
            break
    w = Writer(pool, seed=args.seed, slant=0.0)
    mine = {lab for lab in own} | primed
    for latex in args.latex:
        strokes, missing = w.strokes(latex)
        used = w.last_labels
        share = sum(l in mine for l in used) / max(len(used), 1)
        rows.append((f"imitation ({share:.0%} of symbols {'own or primed' if primed else 'own'}): {latex}"
                     + (f"  [missing {missing}]" if missing else ""), draw(strokes)))
    base = Writer(pickle.load(open(args.symbols, "rb")), seed=args.seed)
    for latex in args.latex[:2]:
        rows.append((f"for contrast, default hand: {latex}", draw(base.strokes(latex)[0])))
    sheet(rows).save(args.out)
    print("wrote", args.out)


def primed_symbols(own, needed, feats, args, k=3, tries=4):
    """{label: [strokes]} for labels the writer lacks, by primed retrieval."""
    import torch
    from graves.data import tokenize
    from graves.ink import to_strokes
    from graves.model import GravesSynthesis, sample
    from .prime_eval import chamfer, points, prime_of
    data = pickle.load(open(args.data, "rb"))
    vi = {t: i for i, t in enumerate(data["vocab"])}
    g = torch.load(args.graves, map_location=args.device, weights_only=False)
    a = g["args"]
    model = GravesSynthesis(len(g["vocab"]), a["hidden"], a["layers"], a["n_window"], a["n_mix"]).to(args.device)
    model.load_state_dict(g["model"])
    torch.manual_seed(args.seed)
    prime = prime_of(own, [l for l in own if l not in NO_SLANT] or list(own), data["std"], data["step"], vi)
    out = {}
    for lab in needed:
        if lab not in feats:
            continue
        ids = [vi.get(t, 1) for t in tokenize(lab)]
        probes = []
        for _ in range(tries):
            seq, _ = sample(model, ids, bias=1.0, device=args.device, prime=prime, max_steps=400)
            st = [x for x in to_strokes(seq, data["std"]) if len(x)]
            if st:
                probes.append(points(st))
        rows = [r for r in feats[lab] if r["legible"]] or feats[lab]
        if not probes:
            continue
        rows.sort(key=lambda r: np.mean([chamfer(points(r["strokes"]), p) for p in probes]))
        out[lab] = [r["strokes"] for r in rows[:k]]
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("features")
    f.add_argument("--mw", default="data/p1/mw_symbols.pkl")
    f.add_argument("--recog", default="runs/recog_mw/best.pt")
    f.add_argument("--device", default="cuda")
    f.add_argument("--out", default="data/p1/mw_features.pkl")
    h = sub.add_parser("holdout")
    h.add_argument("--features", default="data/p1/mw_features.pkl")
    h.add_argument("--min-labels", type=int, default=8)
    d = sub.add_parser("demo")
    d.add_argument("--features", default="data/p1/mw_features.pkl")
    d.add_argument("--symbols", default="data/p1/mw_symbols_all.pkl")
    d.add_argument("--root", default="data/mathwriting-2024")
    d.add_argument("--src", required=True)
    d.add_argument("--seed", type=int, default=0)
    d.add_argument("--out", required=True)
    d.add_argument("--graves", default=None, help="Graves checkpoint: fill missing symbols by primed retrieval")
    d.add_argument("--data", default="data/mw_graves.pkl")
    d.add_argument("--device", default="cuda")
    d.add_argument("latex", nargs="+")
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    {"features": features, "holdout": holdout, "demo": demo}[args.cmd](args)


if __name__ == "__main__":
    main()
