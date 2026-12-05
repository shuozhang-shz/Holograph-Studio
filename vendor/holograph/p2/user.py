"""P2 simulated users: the 60 ICDAR-2013 competition writers of CASIA (C001-C060).

None of the models has seen them: SDT Chinese was trained on writers 001-1020, the recogniser
and discriminators on CASIA train splits. Each writer has 5 online text pages (P16-P20) and
isolated Chinese characters (SDT's test_style_samples images).

A user's kit, i.e. what the user would give us:
  - 15 isolated Chinese characters (SDT style images);
  - the digits and Chinese characters of their first 2 text pages (the "one or two lines of natural
    writing" plus the digits of the glyph sheet), from which the page-style vector is estimated.
Held out for evaluation: the reliable Chinese characters and digits of the other 3 pages.

  python -m p2.user      # -> data/p2/users.pkl
"""
import argparse
import os
import pickle
from collections import defaultdict

import numpy as np

from bench.b2_consistency import reliable
from bench.glyph_features import char_features
from p1.paths import sdt_data

PAGES = "data/casia_comp/pages.pkl"
CHARS = "data/casia_comp/chars_aligned.pkl"
ZH_STYLE = sdt_data("CASIA_CHINESE") + "/test_style_samples"   # p1.paths: data/sdt/CASIA_CHINESE or the SDT archive layout
OUT = "data/p2/users.pkl"


POP = {"rel_h_digit": 0.68, "base_off_digit": -0.14, "gap_digit": 0.14, "gap_cjk": 0.17, "slant_cjk": 7.4,
       "slant_digit": 9.0, "aspect_cjk": 0.0, "aspect_digit": -0.25}     # B2 text-line population medians
SHRINK_N0 = 10


def page_style(rows, shrink=True):
    """The page-style vector from aligned characters of a few lines (B2): sizes and offsets in units
    of the line's median Chinese height Hc."""
    by_line = defaultdict(list)
    for r in rows:
        by_line[(r["page"], r["line"])].append(r)
    acc = defaultdict(list)
    for key, rs in by_line.items():
        rs.sort(key=lambda r: r["pos"])
        zh = [r for r in rs if r["kind"] == "cjk" and reliable(r)]
        if len(zh) < 5:
            continue
        Hc = float(np.median([r["h"] for r in zh]))
        xc = np.array([(r["x0"] + r["x1"]) / 2 for r in zh])
        cb = np.polyfit(xc, [r["y1"] for r in zh], 1)
        acc["Hc"].append(Hc)
        for t, r in enumerate(rs):
            if r["kind"] not in ("cjk", "digit") or not reliable(r):
                continue
            k = r["kind"]
            if np.isfinite(r["slant"]):
                acc[f"slant_{k}"].append(r["slant"])
            acc[f"aspect_{k}"].append(np.log(r["w"] / r["h"]))
            acc[f"rel_h_{k}"].append(r["h"] / Hc)
            if t + 1 < len(rs):
                acc[f"gap_{k}"].append((rs[t + 1]["x0"] - r["x1"]) / Hc)
            if k == "digit":
                acc["base_off_digit"].append((r["y1"] - np.polyval(cb, (r["x0"] + r["x1"]) / 2)) / Hc)
    out = {}
    for k in ("slant_cjk", "slant_digit", "aspect_cjk", "aspect_digit", "rel_h_digit", "gap_cjk", "gap_digit",
              "base_off_digit", "Hc"):
        v = acc.get(k, [])
        raw = float(np.median(v)) if len(v) else np.nan
        out[f"raw_{k}"] = raw
        out[f"n_{k}"] = len(v)
        if shrink and k in POP:
            # empirical-Bayes style shrinkage towards the population: a kit has only ~12 digits
            n0 = SHRINK_N0
            out[k] = (len(v) * raw + n0 * POP[k]) / (len(v) + n0) if len(v) else POP[k]
        else:
            out[k] = raw if len(v) >= 3 else POP.get(k, np.nan)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit-pages", type=int, default=2)
    args = ap.parse_args()
    pages = {(p["writer"], p["page"]): p for p in pickle.load(open(PAGES, "rb"))}
    rows = pickle.load(open(CHARS, "rb"))
    by_w = defaultdict(list)
    for r in rows:
        by_w[r["writer"]].append(r)
    rng = np.random.default_rng(0)
    users = {}
    for w, rs in sorted(by_w.items()):
        pnums = sorted({r["page"] for r in rs})
        kit_p = set(pnums[:args.kit_pages])

        def strokes_of(r):
            p = pages[(r["writer"], r["page"])]
            a, b = r["strokes"]
            return [p["strokes"][t] for t in p["lines"][r["line"]]["strokes"][a:b]]
        kit = [r for r in rs if r["page"] in kit_p]
        held = [r for r in rs if r["page"] not in kit_p]
        style = page_style(kit)
        zh_list = pickle.load(open(os.path.join(ZH_STYLE, f"{w}-f.pkl"), "rb"))
        idx = rng.choice(len(zh_list), 15, replace=False)
        users[w] = {
            "zh_style": np.stack([zh_list[i]["img"] for i in idx]).astype(np.uint8),
            "kit_digits": [(r["ch"], strokes_of(r)) for r in kit if r["kind"] == "digit" and reliable(r)],
            "style": style,
            "held_zh": [strokes_of(r) for r in held if r["kind"] == "cjk" and reliable(r)],
            "held_digits": [(r["ch"], strokes_of(r)) for r in held if r["kind"] == "digit" and reliable(r)],
            "held_style": page_style(held, shrink=False),
            "kit_pages": sorted(kit_p),
        }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    pickle.dump(users, open(OUT, "wb"))
    nd = np.array([len(u["kit_digits"]) for u in users.values()])
    nh = np.array([len(u["held_digits"]) for u in users.values()])
    print(f"{len(users)} users; kit digits median {np.median(nd):.0f} (min {nd.min()}), "
          f"held-out digits median {np.median(nh):.0f} (min {nh.min()}) -> {OUT}")
    s = np.array([[u["style"][k] for k in ("slant_cjk", "slant_digit", "rel_h_digit", "base_off_digit",
                                            "gap_cjk", "gap_digit")] for u in users.values()])
    print("style medians  slant_cjk {:.1f}  slant_digit {:.1f}  rel_h_digit {:.2f}  base_off {:.2f}  gap_cjk {:.2f}  "
          "gap_digit {:.2f}".format(*np.nanmedian(s, 0)))


if __name__ == "__main__":
    main()
