"""P10 step 1: measure every CASIA-OLHWDB writer and choose, for each preset, three source writers
whose handwriting shares the preset's character (neat, hurried, round, ...). A preset is a blend
of its three writers, never one of them: SDT gets 5 style references from each, the page-style
vector and the irregularity are measured on the three together, every symbol comes from one of
the three at random. (CASIA: research use only.)

Per writer, on up to 400 isolated Chinese characters (OLHWDB1.x) and the text lines (OLHWDB2.x):
  slant    median slant of near-vertical segments (deg, + = to the right)
  aspect   median log(width / height)
  turn     median curvature per sample (rounder writing turns more)
  strokes  median of n_strokes / the population median for that character (< 1: strokes joined)
  hurry    z(turn) - z(strokes) + z(step): fast, joined, curvy
  size_sd, base_sd, gap_mean ... row irregularity on the text lines (p3.irregular)

  python -m p10.select          # (GPU) -> data/p10/sources.pkl, runs/p10/writers.json
"""
import argparse
import json
import os
import pickle
from collections import defaultdict

import numpy as np

POT = "data/casia_pot/chars.pkl"
TEXT = "data/casia_text/chars_aligned.pkl"
OUT = "data/p10/sources.pkl"

# preset -> (Chinese name, score of a writer's traits: higher = more of this character)
PRESETS = {
    "neat":    ("工整", lambda t: t["strokes_z"] - t["turn_z"] - abs(t["slant_z"]) - t["hurry_z"] - t["base_sd_z"]),
    "hurried": ("潦草", lambda t: t["hurry_z"] + t["size_sd_z"]),
    "round":   ("圆润", lambda t: t["turn_z"] + t["strokes_z"] - 0.5 * abs(t["slant_z"])),
    "tall":    ("瘦长", lambda t: -t["aspect_z"] - 0.3 * t["hurry_z"]),
    "wide":    ("扁宽", lambda t: t["aspect_z"] - 0.3 * t["hurry_z"]),
    "slanted": ("右斜", lambda t: t["slant_z"] - 0.3 * t["hurry_z"]),
    "cursive": ("连笔", lambda t: -t["strokes_z"] + 0.3 * t["turn_z"] - 0.5 * t["size_sd_z"]),
    "upright": ("方正", lambda t: -abs(t["slant_z"]) - abs(t["aspect_z"]) + t["strokes_z"] - t["turn_z"]),
    "big":     ("字大", lambda t: t["strokes_z"] - 0.5 * t["hurry_z"] + 0.3 * t["aspect_z"]),
    "small":   ("字小", lambda t: -0.5 * t["hurry_z"] - 0.3 * t["aspect_z"] - t["base_sd_z"]),
}
TOP = 25           # candidates per preset; three are drawn from them, no writer used twice


def is_cjk(c):
    return "一" <= c <= "鿿"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    from bench.b2_text import char_features
    from p2.user import page_style
    from p3.irregular import row_stats
    rng = np.random.default_rng(a.seed)
    D = pickle.load(open(POT, "rb"))["chars"]
    # characters most writers wrote, for the stroke-count reference
    cnt = defaultdict(int)
    for w, v in D.items():
        for c in {c for c, _ in v if is_cjk(c)}:
            cnt[c] += 1
    common = sorted(cnt, key=lambda c: -cnt[c])[:1500]       # the 1.0 / 1.1 / 1.2 sets differ
    pick = set(rng.choice(common, 600, replace=False))
    feats, nstk = {}, defaultdict(list)
    for w, v in D.items():
        fs = [(c, char_features(s)) for c, s in v if c in pick and s]
        feats[w] = fs
        for c, f in fs:
            nstk[c].append(f["n_strokes"])
    ref = {c: float(np.median(v)) for c, v in nstk.items()}
    text = pickle.load(open(TEXT, "rb"))
    by_w = defaultdict(list)
    for r in text:
        by_w[r["writer"]].append(r)
    traits = {}
    for w, fs in feats.items():
        if len(fs) < 150 or w not in by_w:
            continue
        al = [x for x in D[w] if x[0].isascii() and x[0].isalnum() and x[1]]
        if len(al) < 55:
            continue
        sl = [f["slant"] for _, f in fs if np.isfinite(f["slant"])]
        rows = defaultdict(list)
        for r in by_w[w]:
            rows[(r["page"], r["line"])].append(r)
        for k in rows:
            rows[k].sort(key=lambda r: r["pos"])
        irr = row_stats(rows)
        traits[w] = {"slant": float(np.median(sl)), "aspect": float(np.median([np.log(f["w"] / f["h"]) for _, f in fs])),
                     "turn": float(np.nanmedian([f["turn"] for _, f in fs])),
                     "strokes": float(np.median([f["n_strokes"] / max(ref[c], 1) for c, f in fs])),
                     "step": float(np.nanmedian([f["step"] for _, f in fs] or [np.nan])),
                     "size_sd": irr.get("size_cv", np.nan), "base_sd": irr.get("base_sd", np.nan)}
    ws = sorted(traits)
    for k in ("slant", "aspect", "turn", "strokes", "step", "size_sd", "base_sd"):
        v = np.array([traits[w][k] for w in ws])
        mu, sd = np.nanmedian(v), np.nanstd(v) + 1e-9
        for w, x in zip(ws, v):
            traits[w][k + "_z"] = float((x - mu) / sd) if np.isfinite(x) else 0.0
    for w in ws:
        t = traits[w]
        t["hurry_z"] = t["turn_z"] - t["strokes_z"] + t["step_z"]
    used, groups, cands = set(), {}, {}
    for name, (zh, score) in PRESETS.items():
        cand = sorted((w for w in ws if w not in used), key=lambda w: -score(traits[w]))[:TOP]
        cands[name] = [int(x) for x in cand]
        g = [int(x) for x in rng.choice(cand, 3, replace=False)]
        used |= set(g)
        groups[name] = g
        print(f"{name:8s} {zh}  writers {g}  " + " ".join(
            f"{k}={np.mean([traits[w][k] for w in g]):+.2f}" for k in ("slant", "aspect", "turn", "strokes", "hurry_z")), flush=True)
    # what the preset builder needs from each source writer
    out = {"groups": groups, "cands": cands, "names": {k: v[0] for k, v in PRESETS.items()}, "writers": {}}
    for name in groups:
        for w in sorted(set(groups[name]) | set(cands[name])):
            v = D[w]
            zh = [(c, s) for c, s in v if is_cjk(c) and s and 4 <= len(s) <= 14]
            idx = rng.choice(len(zh), min(60, len(zh)), replace=False)
            out["writers"][w] = {
                "zh": [zh[i] for i in idx],
                "alnum": [(c, s) for c, s in v if c.isascii() and c.isalnum() and s],
                "sym": [(c, s) for c, s in v if not is_cjk(c) and not (c.isascii() and c.isalnum()) and s],
                "rows": by_w[w], "traits": traits[w]}
    os.makedirs("data/p10", exist_ok=True)
    pickle.dump(out, open(OUT, "wb"))
    os.makedirs("runs/p10", exist_ok=True)
    json.dump({"groups": groups, "traits": {str(w): traits[w] for w in ws}}, open("runs/p10/writers.json", "w"))
    print(f"{len(ws)} writers measured -> {OUT}")


if __name__ == "__main__":
    main()
