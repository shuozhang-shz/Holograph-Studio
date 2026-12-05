"""Pick letter / digit / operator trajectories that look like one writer.

MathWriting has no writer labels, so the ~30 samples per symbol come from many hands.
For every symbol the page needs, this:
  1. keeps only samples the formula recognizer reads as that symbol (drops a "0" that
     reads as "O", a "Y" that reads as "7");
  2. prefers samples whose own slant is closest to the Chinese writer's median slant;
  3. keeps the k samples closest to the symbol's medoid shape, i.e. the tightest group,
     so repeated characters vary like one person's handwriting rather than thirty.

Output pickle: {label: [strokes, ...]} with strokes as lists of (N, 2) arrays, y down.

  <python with torch, scipy> -m p1.select_symbols --out data/p1/mw_symbols_sel.pkl
"""
import argparse
import pickle

import numpy as np
import torch
from PIL import Image

from metrics.style import slant
from recog.model import Recognizer
from recog.render import render
from .content_a32 import characters
from .page import LABEL

NO_SLANT = {"=", "+", ".", ",", ":", "\\{", "\\}", "(", ")"}


def normalized(strokes):
    """Scale so the larger side of the symbol is 1.5 recognizer units (about 48 px)."""
    p = np.concatenate(strokes)
    lo, hi = p.min(0), p.max(0)
    k = 1.5 / max((hi - lo).max(), 1e-6)
    return [(s - lo) * k for s in strokes]


def shape(strokes, n=32):
    img = render(normalized(strokes), None, pen=3.0, pad=2)
    im = Image.fromarray(img).resize((n, n), Image.BILINEAR)
    return np.asarray(im) > 80


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mw", default="data/p1/mw_symbols.pkl")
    ap.add_argument("--recog", default="runs/recog_mw/best.pt")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--cjk", default="data/p1/cjk_307_t045.pkl", help="Chinese glyphs whose slant the letters follow")
    ap.add_argument("--all", action="store_true", help="every MathWriting symbol, not just the A32 page's")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    mw = pickle.load(open(args.mw, "rb"))
    ck = torch.load(args.recog, map_location=args.device, weights_only=False)
    vocab = ck["vocab"]
    index = {t: i for i, t in enumerate(vocab)}
    model = Recognizer(len(vocab) + 2)
    model.load_state_dict(ck["model"])
    model.to(args.device).eval()

    cjk = pickle.load(open(args.cjk, "rb"))["glyphs"]
    cjk_slants = [slant(render(normalized(v), None, pen=3.0) > 128) for vs in cjk.values() for v in vs]
    target = float(np.nanmedian(cjk_slants))
    print(f"Chinese writer's median slant {np.nanmedian(cjk_slants):.1f} deg; letters are chosen to match it")

    labels = sorted(mw) if args.all else sorted({LABEL.get(c, c) for c in characters() if ord(c) < 128})
    out = {}
    for label in labels:
        items = [it["strokes"] for it in mw[label]]
        # 1. legibility: does the recognizer read it as this one symbol?
        imgs = [render(normalized(s), None) for s in items]
        H = -(-max(i.shape[0] for i in imgs) // 16) * 16
        W = -(-max(i.shape[1] for i in imgs) // 16) * 16
        x = torch.zeros(len(imgs), 1, H, W)
        m = torch.ones(len(imgs), H, W, dtype=torch.bool)
        for b, im in enumerate(imgs):
            x[b, 0, :im.shape[0], :im.shape[1]] = torch.from_numpy(im).float() / 255
            m[b, :im.shape[0], :im.shape[1]] = False
        preds = model.greedy(x.to(args.device), m.to(args.device), max_len=6)
        # an isolated X and x look alike to the recognizer, so either case counts
        accept = {index.get(label, -1), index.get(label.swapcase(), -1)} if label.isalpha() else {index.get(label, -1)}
        good = [len(p) == 1 and p[0] in accept for p in preds]
        ok = [s for s, g in zip(items, good) if g]
        if len(ok) < args.k:
            ok = ok + [s for s, g in zip(items, good) if not g][:args.k - len(ok)]
        # 2. prefer samples that already lean like the Chinese writer. Shearing them
        #    instead bends letters without vertical strokes (X, Z), whose slant estimate
        #    is unreliable, so samples are chosen, never transformed.
        straight = ok
        if label not in NO_SLANT and len(ok) > args.k:
            gap = [abs(slant(render(normalized(s), None, pen=3.0) > 128) - target) for s in ok]
            order = np.argsort(np.nan_to_num(gap, nan=90.0))
            straight = [ok[i] for i in order[:max(args.k + 2, len(ok) // 2)]]
        # 3. tightest group around the medoid
        shapes = [shape(s) for s in straight]
        n = len(shapes)
        d = np.zeros((n, n))
        for i in range(n):
            for j in range(i + 1, n):
                d[i, j] = d[j, i] = 1 - (shapes[i] & shapes[j]).sum() / max((shapes[i] | shapes[j]).sum(), 1)
        med = int(np.argmin(d.sum(1)))
        keep = np.argsort(d[med])[:args.k]
        out[label] = [[q.astype(np.float32) for q in straight[i]] for i in keep]
        print(f"{label:12s} samples {len(items):3d}  read correctly {sum(good):3d}  "
              f"kept {len(keep)}  mean 1-IoU in group {d[np.ix_(keep, keep)].sum() / max(len(keep) * (len(keep) - 1), 1):.2f}")
    # Closing brackets read badly in isolation (no "}" and only 3 of 36 ")" pass), so they
    # are mirrored from the opening ones: same hand, guaranteed to pair up.
    for close, open_ in (("\\}", "\\{"), (")", "(")):
        if open_ in out:
            mirrored = []
            for s in out[open_]:
                m = [np.stack([-q[:, 0], q[:, 1]], 1) for q in s]
                # mirroring flips the lean; shear it back to the Chinese writer's slant
                # (safe for brackets: they are mostly vertical, so the estimate holds)
                sh = np.tan(np.radians(slant(render(normalized(m), None, pen=3.0) > 128))) - np.tan(np.radians(target))
                cy = np.concatenate(m)[:, 1].mean()
                mirrored.append([np.stack([q[:, 0] + sh * (q[:, 1] - cy), q[:, 1]], 1).astype(np.float32) for q in m])
            out[close] = mirrored
            print(f"{close:12s} mirrored from {open_}")
    with open(args.out, "wb") as f:
        pickle.dump(out, f)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
