"""One real CASIA-OLHWDB writer's letters and digits as a writing pool.

The SDT team's CASIA_ENGLISH package holds, for each of 1020 CASIA writers, real pen
trajectories of the 62 letters and digits (one sample each); the same writer ids appear
in its CASIA_CHINESE package. Records are {"tag_char", "fname": "<writer>.pot",
"coordinates": (N, 5) absolute x, y, pen_down, stroke_end, char_end}.

  python -m p1.casia_writer --writer 307 --out data/p1/casia_307_latin.pkl
"""
import argparse
import pickle

import lmdb
import numpy as np
from p1.paths import sdt_data

ROOT = sdt_data("CASIA_ENGLISH")   # p1.paths: data/sdt/CASIA_ENGLISH or the SDT archive layout


def strokes_of(coords):
    """(N, 5) absolute coordinates -> list of (M, 2) strokes, y down."""
    c = np.asarray(coords, np.float64)
    out, start = [], 0
    for i in range(len(c)):
        if c[i, 3] == 1 or c[i, 4] == 1 or i == len(c) - 1:
            if i + 1 - start >= 1:
                out.append(c[start:i + 1, :2].copy())
            start = i + 1
            if c[i, 4] == 1:
                break
    return [s for s in out if len(s)]


def writer_samples(writer, root=ROOT):
    """{char: [strokes]} for one writer, from both splits."""
    out = {}
    for split in ("train", "test"):
        env = lmdb.open(f"{root}/{split}", readonly=True, lock=False)
        with env.begin() as t:
            for i in range(int(t.get(b"num_sample"))):
                r = pickle.loads(t.get(str(i).encode()))
                if r["fname"].split(".")[0] == writer:
                    out.setdefault(r["tag_char"], []).append(strokes_of(r["coordinates"]))
    return out


def vary(strokes, rng, amount=1.0):
    """One natural-looking variant of a glyph: small rotation, shear and anisotropic
    scale, plus a smooth low-frequency wobble (about 2% of the glyph size). The writer
    has one sample per character; repeated characters on a page should still differ."""
    p = np.concatenate(strokes)
    lo, hi = p.min(0), p.max(0)
    c, size = (lo + hi) / 2, max((hi - lo).max(), 1e-6)
    th = np.radians(rng.uniform(-3, 3) * amount)
    A = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]) @ \
        np.array([[1 + rng.uniform(-0.05, 0.05) * amount, rng.uniform(-0.06, 0.06) * amount],
                  [0, 1 + rng.uniform(-0.05, 0.05) * amount]])
    f, ph = rng.uniform(0.6, 1.6, (2, 2)), rng.uniform(0, 2 * np.pi, (2, 2))
    out = []
    for s in strokes:
        q = (s - c) @ A.T
        u = (s - c) / size
        q[:, 0] += 0.02 * amount * size * np.sin(f[0, 0] * np.pi * u[:, 1] + ph[0, 0]) * np.cos(f[0, 1] * np.pi * u[:, 0] + ph[0, 1])
        q[:, 1] += 0.02 * amount * size * np.sin(f[1, 0] * np.pi * u[:, 0] + ph[1, 0]) * np.cos(f[1, 1] * np.pi * u[:, 1] + ph[1, 1])
        out.append(q + c)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--writer", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--variants", type=int, default=5, help="variants per real sample (the sample itself included)")
    ap.add_argument("--base", default=None, help="pool to merge into, e.g. data/p1/mw_symbols_all.pkl")
    args = ap.parse_args()
    s = writer_samples(args.writer)
    rng = np.random.default_rng(int(args.writer) if args.writer.isdigit() else 0)
    mine = {ch: [g for real in v for g in [real] + [vary(real, rng) for _ in range(args.variants - 1)]] for ch, v in s.items()}
    pool = dict(pickle.load(open(args.base, "rb"))) if args.base else {}
    pool.update(mine)
    pickle.dump(pool, open(args.out, "wb"))
    print(f"writer {args.writer}: {len(s)} characters from CASIA, {args.variants} variants each; "
          f"pool has {len(pool)} symbols -> {args.out}")


if __name__ == "__main__":
    main()
