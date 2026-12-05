"""P10: add presets to the existing ones without disturbing them (p10.select would redraw every
group). Writers' traits come from runs/p10/writers.json (p10.select); writers already used by a
preset (data/p10/used.json: source and Chinese writers) are excluded. For each new preset: three
source writers (page style, letters, symbols) and its candidates (the Chinese blend is drawn
from them by p10.search), exported into data/p10/sources.pkl next to the existing presets.

  python -m p10.add [--only neatest]      # (GPU)

neatest (最工整, user: "still not the neatest I imagined"): the most extreme neat writers -- strokes
complete (twice the weight), not hurried (twice), steady size and baseline (1.5x), upright, and
straight rather than round (kaishu-like); drawn from the 8 best instead of 12.
"""
import argparse
import json
import pickle

import numpy as np

NEAT = lambda t: t["strokes_z"] - t["hurry_z"] - t["base_sd_z"] - t["size_sd_z"]
NEW = {
    "neat_slim":   ("工整清秀", lambda t: NEAT(t) - 1.2 * t["aspect_z"]),
    "neat_round":  ("工整圆润", lambda t: NEAT(t) + 1.2 * t["turn_z"]),
    "neat_slant":  ("工整右斜", lambda t: NEAT(t) + 1.2 * t["slant_z"]),
    "neat_square": ("工整楷正", lambda t: NEAT(t) - t["turn_z"] - abs(t["slant_z"]) + 0.5 * t["aspect_z"]),
    "neatest":     ("最工整", lambda t: 2 * t["strokes_z"] - 2 * t["hurry_z"] - 1.5 * t["base_sd_z"] - 1.5 * t["size_sd_z"]
                    - 1.5 * abs(t["slant_z"]) - 0.5 * t["turn_z"]),
}
DRAW = {"neatest": 8}       # draw the three from the best DRAW candidates (default 12)
TOP = 25


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=None, help="add only these (the others are already in)")
    a = ap.parse_args()
    from p10.select import is_cjk
    W = json.load(open("runs/p10/writers.json"))["traits"]
    traits = {int(w): t for w, t in W.items()}
    used = set(json.load(open("data/p10/used.json")))
    src = pickle.load(open("data/p10/sources.pkl", "rb"))
    used |= {w for g in src["groups"].values() for w in g}
    rng = np.random.default_rng(7)
    D = pickle.load(open("data/casia_pot/chars.pkl", "rb"))["chars"]
    text = pickle.load(open("data/casia_text/chars_aligned.pkl", "rb"))
    need = set()
    for name, (zh, score) in NEW.items():
        if a.only and name not in a.only:
            continue
        cand = sorted((w for w in traits if w not in used), key=lambda w: -score(traits[w]))[:TOP]
        g = [int(x) for x in rng.choice(cand[:DRAW.get(name, 12)], 3, replace=False)]
        used |= set(g)
        src["groups"][name] = g
        src["cands"][name] = [int(x) for x in cand if x not in g]
        src["names"][name] = zh
        need |= set(cand)
        print(f"{name:12s} {zh}  writers {g}  " + " ".join(
            f"{k}={np.mean([traits[w][k] for w in g]):+.2f}" for k in ("slant", "aspect", "turn", "strokes", "hurry_z",
                                                                       "base_sd_z", "size_sd_z")), flush=True)
    rows = {}
    for r in text:
        if r["writer"] in need:
            rows.setdefault(r["writer"], []).append(r)
    for w in need:
        if w in src["writers"]:
            continue
        v = D[w]
        zh = [(c, s) for c, s in v if is_cjk(c) and s and 4 <= len(s) <= 14]
        idx = rng.choice(len(zh), min(60, len(zh)), replace=False)
        src["writers"][w] = {"zh": [zh[i] for i in idx],
                             "alnum": [(c, s) for c, s in v if c.isascii() and c.isalnum() and s],
                             "sym": [(c, s) for c, s in v if not is_cjk(c) and not (c.isascii() and c.isalnum()) and s],
                             "rows": rows.get(w, []), "traits": traits[w]}
    pickle.dump(src, open("data/p10/sources.pkl", "wb"))
    print("presets:", list(src["groups"]))


if __name__ == "__main__":
    main()
