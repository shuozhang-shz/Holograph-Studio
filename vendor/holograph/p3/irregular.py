"""How irregular is a page? The same row statistics for the user's real homework rows
(p3.homework style rows) and for generated pages (StylePage.glyphs), so the generator's random
variation can be set to the user's.

  per row of >= 4 confident Chinese characters (Hc = the row's median Chinese height):
    size_cv     std / median of Chinese heights
    base_sd     std of Chinese bottoms around the row's fitted line, / Hc
    gap_cv      std / mean of gaps after Chinese characters
    tilt_deg    angle of the fitted bottom line
    rotate_sd   std of per-character slant, degrees
  per page: row start x std (/ Hc)

  python -m p3.irregular            # -> runs/p3/irregular.json
"""
import json
import pickle
from collections import defaultdict

import numpy as np


def row_stats(rows):
    """rows: {key: [char dicts with x0 x1 y0 y1 h kind top1 slant, in order]}"""
    out = defaultdict(list)
    starts = defaultdict(list)
    for key, rs in rows.items():
        zh = [r for r in rs if r["kind"] == "cjk" and r.get("top1", True)]
        if len(zh) < 4:
            continue
        Hc = float(np.median([r["h"] for r in zh]))
        h = np.array([r["h"] for r in zh])
        out["size_cv"].append(h.std() / Hc)
        xc = np.array([(r["x0"] + r["x1"]) / 2 for r in zh])
        yb = np.array([r["y1"] for r in zh])
        k, b = np.polyfit(xc, yb, 1)
        out["base_sd"].append(np.std(yb - (k * xc + b)) / Hc)
        out["tilt_deg"].append(np.degrees(np.arctan(k)))
        gaps = [(rs[i + 1]["x0"] - rs[i]["x1"]) / Hc for i in range(len(rs) - 1) if rs[i]["kind"] == "cjk"]
        if len(gaps) >= 3:
            g = np.array(gaps)
            out["gap_cv"].append(g.std() / max(abs(g.mean()), 1e-6))
            out["gap_mean"].append(g.mean())
        sl = [r["slant"] for r in zh if np.isfinite(r.get("slant", np.nan))]
        if len(sl) >= 3:
            out["rotate_sd"].append(float(np.std(sl)))
        starts[key[0]].append(min(r["x0"] for r in rs) / Hc)
    res = {k: float(np.median(v)) for k, v in out.items()}
    res["n_rows"] = len(out["size_cv"])
    sd = [np.std(v) for v in starts.values() if len(v) >= 3]
    res["start_sd"] = float(np.median(sd)) if sd else float("nan")
    return res


def real_rows():
    d = pickle.load(open("data/p3/me/hw_style.pkl", "rb"))
    rows = defaultdict(list)
    for r in d["rows"]:
        rows[(r["page"], r["line"])].append(r)
    return rows


def generated_rows(pages):
    from bench.b2_text import char_features
    rows = defaultdict(list)
    for pi, glyphs in enumerate(pages):
        for g in glyphs:
            f = char_features(g["strokes"])
            f.update(kind=g["kind"], top1=True)
            rows[(pi, g["line"])].append(f)
    for k in rows:
        rows[k].sort(key=lambda r: r["x0"])
    return rows


def main():
    from p3.demo import P3_PAGES, Ctx
    from p2.scenes import SCENES, build
    ctx = Ctx()
    pages = []
    names = list(P3_PAGES) + ["calculus", "physics", "stats", "notes", "answers", "sequence"]
    for k, n in enumerate(names):
        blocks = P3_PAGES[n][1] if n in P3_PAGES else SCENES[n][1]
        page = ctx.page("me", seed=50 + k, paper="ruled_cream")
        build(page, blocks)
        pages.append(page.glyphs)
    res = {"real_homework": row_stats(real_rows()), "generated": row_stats(generated_rows(pages))}
    json.dump(res, open("runs/p3/irregular.json", "w"), indent=1)
    for k in ("size_cv", "base_sd", "gap_cv", "gap_mean", "tilt_deg", "rotate_sd", "start_sd", "n_rows"):
        print(f"{k:10s} real {res['real_homework'].get(k, float('nan')):7.3f}   generated {res['generated'].get(k, float('nan')):7.3f}")


if __name__ == "__main__":
    main()
