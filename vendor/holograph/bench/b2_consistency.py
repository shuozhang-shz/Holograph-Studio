"""B2 step 1: which writing-style features does a writer keep across scripts?

Isolated characters (CASIA-OLHWDB1.0-1.2, 1020 writers, real pen trajectories): for every writer,
the mean of each feature over their Chinese characters, over their digits and over their Latin
letters. Each feature is first standardised within its character class (so that "8 has more
ink than 1" does not count as style).

Across writers we report:
  r(zh, digit), r(zh, latin)      cross-script correlation of the writer means
  rel(zh), rel(digit), rel(latin) split-half reliability of each mean (Spearman-Brown corrected)
  r_true = r / sqrt(rel_a * rel_b) the correlation the two means would have without sampling noise;
                                   near 1 means "the same trait in both scripts"

  python -m bench.b2_consistency iso      # -> runs/b2/consistency_iso.json
  python -m bench.b2_consistency lines    # same on natural text lines (after b2_text align), plus
                                          # page-level features and isolated-vs-text agreement
"""
import argparse
import json
import pickle
from multiprocessing import Pool

import numpy as np

from .b2_text import char_features, kind

POT = "data/casia_pot/chars.pkl"
FEATS = ["h", "w", "aspect", "slant", "step", "step_rel", "turn", "n_strokes", "ink_rel", "pen_up_rel"]


def derived(f):
    f["aspect"] = np.log(f["w"] / f["h"])
    f["step_rel"] = f["step"] / f["h"]
    f["ink_rel"] = f["ink"] / f["h"]
    f["pen_up_rel"] = f["pen_up"] / f["h"]
    f["h"] = np.log(f["h"])
    f["w"] = np.log(f["w"])
    return f


def _writer(args):
    w, samples, n_zh, seed = args
    rng = np.random.default_rng(seed)
    zh = [i for i, (c, _) in enumerate(samples) if kind(c) == "cjk"]
    keep = set(rng.choice(zh, min(n_zh, len(zh)), replace=False).tolist())
    rows = []
    for i, (c, s) in enumerate(samples):
        k = kind(c)
        if k in ("digit", "latin") or i in keep:
            if not s or sum(len(x) for x in s) < 2:
                continue
            f = derived(char_features(s))
            rows.append((w, c, k, [f[n] for n in FEATS]))
    return rows


def spearman_brown(r):
    return 2 * r / (1 + r)


def iso(args):
    D = pickle.load(open(POT, "rb"))
    jobs = [(w, v, args.n_zh, w) for w, v in D["chars"].items()]
    import multiprocessing as mp
    with mp.get_context("spawn").Pool(args.procs) as pool:      # spawn: 64 GB per-user cap on the server
        rows = [r for rs in pool.imap(_writer, jobs, chunksize=4) for r in rs]
    W = np.array([r[0] for r in rows])
    C = np.array([r[1] for r in rows])
    K = np.array([r[2] for r in rows])
    X = np.array([r[3] for r in rows], float)
    print(f"{len(rows)} samples from {len(set(W))} writers", flush=True)
    # standardise within class (robust: median / MAD), then clip
    Z = np.full_like(X, np.nan)
    for c in np.unique(C):
        m = C == c
        if m.sum() < 30:
            continue
        med = np.nanmedian(X[m], 0)
        mad = np.nanmedian(np.abs(X[m] - med), 0) * 1.4826 + 1e-9
        Z[m] = np.clip((X[m] - med) / mad, -5, 5)
    writers = np.array(sorted(set(W)))
    rng = np.random.default_rng(0)

    def means(kd, half=None):
        """writer x feature means over characters of this kind; half = 0/1 picks a random half."""
        out = np.full((len(writers), len(FEATS)), np.nan)
        for a, w in enumerate(writers):
            idx = np.flatnonzero((W == w) & (K == kd))
            if half is not None:
                idx = idx[np.random.default_rng(int(w)).permutation(len(idx))]
                idx = idx[half::2]
            if len(idx) >= 3:
                out[a] = np.nanmean(Z[idx], 0)
        return out

    M = {k: means(k) for k in ("cjk", "digit", "latin")}
    Hh = {k: (means(k, 0), means(k, 1)) for k in ("cjk", "digit", "latin")}

    def corr(a, b):
        ok = np.isfinite(a) & np.isfinite(b)
        return float(np.corrcoef(a[ok], b[ok])[0, 1]), int(ok.sum())

    def boot(a, b, n=2000):
        ok = np.isfinite(a) & np.isfinite(b)
        a, b = a[ok], b[ok]
        rs = []
        for _ in range(n):
            i = rng.integers(0, len(a), len(a))
            rs.append(np.corrcoef(a[i], b[i])[0, 1])
        return [float(np.percentile(rs, 2.5)), float(np.percentile(rs, 97.5))]

    res = {"n_writers": len(writers), "n_zh_per_writer": args.n_zh, "features": {}}
    for j, name in enumerate(FEATS):
        e = {}
        for k in ("cjk", "digit", "latin"):
            e[f"rel_{k}"] = spearman_brown(corr(Hh[k][0][:, j], Hh[k][1][:, j])[0])
        for other in ("digit", "latin"):
            r, n = corr(M["cjk"][:, j], M[other][:, j])
            e[f"r_cjk_{other}"] = r
            e[f"r_cjk_{other}_ci"] = boot(M["cjk"][:, j], M[other][:, j])
            denom = np.sqrt(max(e["rel_cjk"], 1e-3) * max(e[f"rel_{other}"], 1e-3))
            e[f"r_true_cjk_{other}"] = float(r / denom)
        r, _ = corr(M["digit"][:, j], M["latin"][:, j])
        e["r_digit_latin"] = r
        res["features"][name] = e
        print(f"{name:10s} r(zh,digit) {e['r_cjk_digit']:+.2f} [{e['r_cjk_digit_ci'][0]:+.2f},{e['r_cjk_digit_ci'][1]:+.2f}] "
              f"true {e['r_true_cjk_digit']:+.2f} | r(zh,latin) {e['r_cjk_latin']:+.2f} true {e['r_true_cjk_latin']:+.2f} | "
              f"rel zh {e['rel_cjk']:.2f} digit {e['rel_digit']:.2f} latin {e['rel_latin']:.2f} | r(digit,latin) {r:+.2f}",
              flush=True)
    np.savez("runs/b2/consistency_iso_means.npz", writers=writers, feats=np.array(FEATS),
             **{k: v for k, v in M.items()})
    json.dump(res, open(args.out, "w"), indent=1)
    print("wrote", args.out)


LINE_FEATS = FEATS + ["rel_h", "gap_next", "base_off", "mid_off"]


def reliable(r):
    """Chinese: the recogniser's top-1 is the transcript character. Digits and letters are ambiguous
    one at a time (0/O/o, 1/l/I, 2/Z/z), so for them: the transcript character gets p >= 0.05."""
    if r["kind"] == "cjk":
        return r["top1"]
    return np.isfinite(r["logp"]) and r["logp"] >= np.log(0.05)


def lines(args):
    """Natural text lines. Characters come from the recogniser-guided alignment; only characters the
    recogniser accepts (see `reliable`) are used, so segmentation errors are mostly excluded.
    Page-level features per character (all relative to the line's median Chinese height Hc):
      rel_h     height / Hc
      gap_next  horizontal gap to the next character / Hc
      base_off  bottom edge minus the line's robust baseline (fitted to Chinese bottoms) / Hc
      mid_off   vertical centre minus the line's fitted centre line / Hc
    """
    rows = pickle.load(open(args.chars, "rb"))
    by_line = {}
    for r in rows:
        by_line.setdefault((r["writer"], r["page"], r["line"]), []).append(r)
    recs = []
    for key, rs in by_line.items():
        rs.sort(key=lambda r: r["pos"])
        zh = [r for r in rs if r["kind"] == "cjk" and reliable(r)]
        if len(zh) < 5:
            continue
        Hc = float(np.median([r["h"] for r in zh]))
        xc = np.array([(r["x0"] + r["x1"]) / 2 for r in zh])
        A = np.stack([xc, np.ones_like(xc)], 1)
        cb = np.linalg.lstsq(A, np.array([r["y1"] for r in zh]), rcond=None)[0]
        cm = np.linalg.lstsq(A, np.array([(r["y0"] + r["y1"]) / 2 for r in zh]), rcond=None)[0]
        for t, r in enumerate(rs):
            if r["kind"] not in ("cjk", "digit", "latin") or not reliable(r) or r["h"] <= 0:
                continue
            f = derived(dict(r))
            x = (r["x0"] + r["x1"]) / 2
            f["rel_h"] = r["h"] / Hc
            f["gap_next"] = (rs[t + 1]["x0"] - r["x1"]) / Hc if t + 1 < len(rs) else np.nan
            f["base_off"] = (r["y1"] - (cb[0] * x + cb[1])) / Hc
            f["mid_off"] = ((r["y0"] + r["y1"]) / 2 - (cm[0] * x + cm[1])) / Hc
            recs.append((r["writer"], r["page"], r["line"], r["ch"], r["kind"], [f[n] for n in LINE_FEATS]))
    W = np.array([q[0] for q in recs]); P = np.array([q[1] for q in recs]); L = np.array([q[2] for q in recs])
    C = np.array([q[3] for q in recs]); K = np.array([q[4] for q in recs])
    X = np.array([q[5] for q in recs], float)
    print(f"{len(recs)} characters, {len(set(W))} writers; digits {np.sum(K == 'digit')}", flush=True)
    # standardise: digits and letters within class, Chinese within kind (too many rare classes)
    Z = np.full_like(X, np.nan)
    groups = [(C == c) & (K != "cjk") for c in np.unique(C[K != "cjk"])] + [K == "cjk"]
    for m in groups:
        if m.sum() < 30:
            continue
        med = np.nanmedian(X[m], 0)
        mad = np.nanmedian(np.abs(X[m] - med), 0) * 1.4826 + 1e-9
        Z[m] = np.clip((X[m] - med) / mad, -5, 5)
    writers = np.array(sorted(set(W)))
    rng = np.random.default_rng(0)

    def means(kd, half=None, min_n=3):
        out = np.full((len(writers), len(LINE_FEATS)), np.nan)
        for a, w in enumerate(writers):
            m = (W == w) & (K == kd)
            if half is not None:
                m &= (L % 2) == half                 # split halves by line parity
            idx = np.flatnonzero(m)
            if len(idx) >= min_n:
                out[a] = np.nanmean(Z[idx], 0)
        return out

    M = {k: means(k, min_n=args.min_digits if k == "digit" else 3) for k in ("cjk", "digit")}
    Hh = {k: (means(k, 0), means(k, 1)) for k in ("cjk", "digit")}

    def corr(a, b):
        ok = np.isfinite(a) & np.isfinite(b)
        return (float(np.corrcoef(a[ok], b[ok])[0, 1]) if ok.sum() > 10 else np.nan), int(ok.sum())

    def boot(a, b, n=2000):
        ok = np.isfinite(a) & np.isfinite(b)
        a, b = a[ok], b[ok]
        rs = [np.corrcoef(a[i], b[i])[0, 1] for i in (rng.integers(0, len(a), len(a)) for _ in range(n))]
        return [float(np.percentile(rs, 2.5)), float(np.percentile(rs, 97.5))]

    iso = np.load("runs/b2/consistency_iso_means.npz")
    iso_idx = {int(w): i for i, w in enumerate(iso["writers"])}
    iso_feats = list(iso["feats"])
    res = {"n_chars": len(recs), "features": {}}
    for j, name in enumerate(LINE_FEATS):
        e = {}
        for k in ("cjk", "digit"):
            e[f"rel_{k}"] = spearman_brown(corr(Hh[k][0][:, j], Hh[k][1][:, j])[0])
        r, n = corr(M["cjk"][:, j], M["digit"][:, j])
        e.update(r_cjk_digit=r, n_writers=n, r_cjk_digit_ci=boot(M["cjk"][:, j], M["digit"][:, j]),
                 r_true_cjk_digit=float(r / np.sqrt(max(e["rel_cjk"], 1e-3) * max(e["rel_digit"], 1e-3))))
        if name in iso_feats:                       # isolated characters vs natural text, same writer
            jj = iso_feats.index(name)
            for k in ("cjk", "digit"):
                a = np.array([iso[k][iso_idx[w], jj] if w in iso_idx else np.nan for w in writers])
                e[f"r_iso_text_{k}"] = corr(a, M[k][:, j])[0]
        res["features"][name] = e
        print(f"{name:10s} r(zh,digit) {e['r_cjk_digit']:+.2f} [{e['r_cjk_digit_ci'][0]:+.2f},{e['r_cjk_digit_ci'][1]:+.2f}] "
              f"true {e['r_true_cjk_digit']:+.2f} n {n} | rel zh {e['rel_cjk']:.2f} digit {e['rel_digit']:.2f} | "
              f"iso~text zh {e.get('r_iso_text_cjk', np.nan):+.2f} digit {e.get('r_iso_text_digit', np.nan):+.2f}",
              flush=True)
    # raw (unstandardised) population summary of the page-level features, digits vs Chinese
    for name in ("rel_h", "gap_next", "base_off", "mid_off"):
        j = LINE_FEATS.index(name)
        res["features"][name]["median_cjk"] = float(np.nanmedian(X[K == "cjk", j]))
        res["features"][name]["median_digit"] = float(np.nanmedian(X[K == "digit", j]))
    np.savez("runs/b2/consistency_lines_means.npz", writers=writers, feats=np.array(LINE_FEATS), **M)
    json.dump(res, open(args.out_lines, "w"), indent=1)
    print("wrote", args.out_lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["iso", "lines"])
    ap.add_argument("--chars", default="data/casia_text/chars_aligned.pkl")
    ap.add_argument("--min-digits", type=int, default=5)
    ap.add_argument("--out-lines", default="runs/b2/consistency_lines.json")
    ap.add_argument("--n-zh", type=int, default=400)
    ap.add_argument("--procs", type=int, default=16)
    ap.add_argument("--out", default="runs/b2/consistency_iso.json")
    args = ap.parse_args()
    {"iso": iso, "lines": lines}[args.cmd](args)


if __name__ == "__main__":
    main()
