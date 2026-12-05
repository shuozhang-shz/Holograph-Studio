"""P5b: set the irregularity parameters (row-level IRREG, formula-level LOOSE, pen width) so the
generated pages measure like the person's real pages, with no hand tuning:

  start from the population prior below, then repeat: write test pages and formulas with the
  current parameters, measure them with exactly the detectors used on the real pages
  (p3.irregular, p3.fractions, p3.formula_loose), move every parameter towards its target
  (ratio for spreads and sizes, difference for offsets and angles; damped, clipped).

  python -m p3.calibrate --name me_auto --rounds 4      # -> data/p3/<name>/calib.json, runs/p5/<name>/calib.json
"""
import argparse
import copy
import json
import math
import os
import pickle
from collections import defaultdict

import numpy as np

# population-like starting point (the values the first hand-tuned person needed; any start works)
PRIOR_IRREG = {"size_sd": 0.12, "base_sd": 0.06, "gap_sd": 0.40, "gap_scale": 0.85,
               "tilt_mean": -0.5, "tilt_sd": 0.6, "start_sd": 1.0}
PRIOR_LOOSE = {"off_sd": 0.10, "gap_mean": 0.40, "gap_sd": 0.15, "bar_tilt_mean": 0.0, "bar_tilt_sd": 2.0,
               "bar_end_sd": 0.08, "glyph_pos_sd": 0.03, "glyph_size_sd": 0.07,
               "sup": {"scale": 0.85, "scale_sd": 0.15, "raise": 0.80, "raise_sd": 0.20, "gap": 0.10, "gap_sd": 0.08},
               "sub": {"scale": 0.85, "scale_sd": 0.15, "raise": -0.10, "raise_sd": 0.12, "gap": 0.10, "gap_sd": 0.08},
               "root_h": 0.80, "root_clear": 0.25, "root_over": 0.08, "root_tick": 0.40, "root_tilt": 2.0,
               "cell_dx_sd": 0.04, "cell_dy_sd": 0.025}

TEXTS = ["今天上课讲了函数的极限和连续，下课后要把例题再做一遍。",
         "第二题的答案是 3.5，我算错了一次，后来发现是符号写反了。",
         "这道题先求导数，再判断单调区间，最后比较端点的函数值。",
         "实验测得的数据和理论值相差不大，误差主要来自读数。",
         "根据题意列出方程组，解得 x = 2，y = -1，代回检验成立。",
         "本周的作业一共五道题，其中第四题需要画图说明。",
         "注意积分的上下限，换元以后要跟着改变，不然结果不对。",
         "老师说期中考试的范围是前六章，重点是级数和微分方程。"]
FRACS = ["\\frac{1}{2} + \\frac{1}{3} = \\frac{5}{6}", "\\frac{a+b}{2} \\geq \\sqrt{ab}", "y = \\frac{x^{2} - 1}{x + 1}",
         "\\frac{dy}{dx} = \\frac{2x}{3y^{2}}", "P = \\frac{3}{10}", "\\frac{\\pi}{4} + \\frac{n}{n+1}",
         "\\frac{\\sin x}{x}", "k = \\frac{y_{2} - y_{1}}{x_{2} - x_{1}}",
         "a_{n+1} = a_{n} + d", "x^{2} - y^{2} = (x-y)(x+y)", "v_{0} t + a t^{2}", "b_{k} = 3^{k}", "T_{1} + T_{2} = 2T"]


def _ratio(t, m, lo=0.6, hi=1.6, damp=0.8):
    if not (np.isfinite(t) and np.isfinite(m)) or m <= 1e-6:
        return 1.0
    return float(np.clip((t / m) ** damp, lo, hi))


def measure(prof, paper, seed):
    from p1.page import DPI, H
    from p3.formula_loose import TEST, matrices_in, roots_in, scripts_in, summary as lsum
    from p3.fractions import find_fractions, summary as fsum
    from p3.irregular import generated_rows, row_stats
    mm = 25.4 / DPI
    pages = []
    for k in range(4):
        page = prof.page(seed + k, paper)
        for t in TEXTS[k::2] + TEXTS[(k + 1) % 2::2]:
            page.line(t, 0.0)
            if page.y > 0.85 * H:
                break
        pages.append(page.glyphs)
    rows = row_stats(generated_rows(pages))
    fr, sc, rt, mx = [], [], [], []
    char_h = prof.kit["paper"].get("hc_mm", 4.6)
    for k in range(6):
        for f in FRACS + TEST:
            page = prof.page(seed + 50 + k, paper)
            try:
                page.line(f"${f}$", 0.0)
            except (KeyError, ValueError):
                continue
            S = [q * mm for g in page.glyphs if g["kind"] == "math" for q in g["strokes"]]
            fr += find_fractions(S)
            lb = sorted(page.math.last_boxes, key=lambda x: x["box"][0])
            # scripts only where the detector can see them: not inside fractions or under big
            # operators (there it pairs numerator with denominator glyphs; those scripts keep the
            # TeX placement anyway)
            if not any(t in f for t in ("\\frac", "\\sum", "\\lim", "\\int", "matrix")):
                sc += scripts_in([x["box"] for x in lb], [x["label"].isalnum() and len(x["label"]) == 1 for x in lb])
            rt += roots_in(S)
            mx += matrices_in(S, char_h)
    loose = {"sup": lsum([x for x in sc if x["kind"] == "sup"], ("size", "raise", "gapx")),
             "sub": lsum([x for x in sc if x["kind"] == "sub"], ("size", "raise", "gapx")),
             "root": lsum(rt, ("tick", "bar_tilt", "over", "clear", "height_ratio")),
             "matrix": lsum(mx, ("row_sd", "col_sd", "bracket"))}
    return {"rows": rows, "fractions": fsum(fr) if fr else {"n": 0}, "loose": loose}


def _g(d, *ks, stat="median"):
    for k in ks:
        if not isinstance(d, dict) or k not in d:
            return float("nan")
        d = d[k]
    if isinstance(d, dict):
        return float(d.get(stat, float("nan")))
    return float(d)


def update(irr, loose, T, M, min_n=8):
    """One step towards the targets T from the measurement M (both measure() dicts)."""
    irr, loose = copy.deepcopy(irr), copy.deepcopy(loose)
    clip = lambda v, a, b: float(min(max(v, a), b))
    tr, mr = T["rows"], M["rows"]
    if tr.get("n_rows", 0) >= min_n:
        irr["size_sd"] *= _ratio(tr["size_cv"], mr["size_cv"], damp=1.5)
        irr["base_sd"] *= _ratio(tr["base_sd"], mr["base_sd"], damp=1.5)
        irr["gap_sd"] *= _ratio(tr["gap_cv"], mr["gap_cv"])
        irr["gap_scale"] *= _ratio(tr["gap_mean"], mr["gap_mean"], damp=1.0)
        irr["tilt_mean"] += 0.8 * (tr["tilt_deg"] - mr["tilt_deg"])
        if np.isfinite(tr.get("start_sd", np.nan)) and np.isfinite(mr.get("start_sd", np.nan)):
            irr["start_sd"] *= _ratio(tr["start_sd"], mr["start_sd"])
    tf, mf = T["fractions"], M["fractions"]
    if tf.get("n", 0) >= min_n and mf.get("n", 0) >= 3:
        loose["off_sd"] *= _ratio((_g(tf, "num_off", stat="sd") + _g(tf, "den_off", stat="sd")) / 2,
                                  (_g(mf, "num_off", stat="sd") + _g(mf, "den_off", stat="sd")) / 2)
        loose["gap_mean"] *= _ratio((_g(tf, "gap_num") + _g(tf, "gap_den")) / 2, (_g(mf, "gap_num") + _g(mf, "gap_den")) / 2)
        loose["bar_tilt_mean"] += 0.8 * (_g(tf, "bar_tilt", stat="mean") - _g(mf, "bar_tilt", stat="mean"))
        loose["bar_tilt_sd"] *= _ratio(_g(tf, "bar_tilt", stat="sd"), _g(mf, "bar_tilt", stat="sd"))
    tl, ml = T["loose"], M["loose"]
    for part in ("sup", "sub"):
        if tl[part].get("n", 0) >= min_n and ml[part].get("n", 0) >= 3:
            p = loose[part]
            p["scale"] = float(np.clip(p["scale"] * _ratio(_g(tl, part, "size"), _g(ml, part, "size")), 0.5, 1.2))
            p["raise"] += 0.6 * (_g(tl, part, "raise") - _g(ml, part, "raise"))
            p["gap"] += 0.6 * (_g(tl, part, "gapx") - _g(ml, part, "gapx"))
    # bounds: a statistic that does not respond to its parameter (detector picking up other
    # structures) must not drive the parameter somewhere absurd
    loose["sup"]["raise"] = clip(loose["sup"]["raise"], 0.4, 1.3)
    loose["sub"]["raise"] = clip(loose["sub"]["raise"], -0.45, 0.25)
    for part in ("sup", "sub"):
        loose[part]["gap"] = clip(loose[part]["gap"], -0.05, 0.4)
    if tl["root"].get("n", 0) >= min_n and ml["root"].get("n", 0) >= 3:
        loose["root_tick"] *= _ratio(_g(tl, "root", "tick"), _g(ml, "root", "tick"))
        loose["root_tilt"] = clip(loose["root_tilt"] + 0.6 * (_g(tl, "root", "bar_tilt") - _g(ml, "root", "bar_tilt")), -4.0, 9.0)
        loose["root_clear"] *= _ratio(_g(tl, "root", "clear"), _g(ml, "root", "clear"))
        loose["root_h"] *= _ratio(_g(tl, "root", "height_ratio"), _g(ml, "root", "height_ratio"))
    if tl["matrix"].get("n", 0) >= 3 and ml["matrix"].get("n", 0) >= 3:
        loose["cell_dx_sd"] *= _ratio(_g(tl, "matrix", "col_sd"), _g(ml, "matrix", "col_sd"))
        loose["cell_dy_sd"] *= _ratio(_g(tl, "matrix", "row_sd"), _g(ml, "matrix", "row_sd"))
    return irr, loose


def errors(T, M):
    """Relative error of every matched statistic (for the report)."""
    pairs = {
        "size_cv": (T["rows"].get("size_cv"), M["rows"].get("size_cv")),
        "base_sd": (T["rows"].get("base_sd"), M["rows"].get("base_sd")),
        "gap_cv": (T["rows"].get("gap_cv"), M["rows"].get("gap_cv")),
        "gap_mean": (T["rows"].get("gap_mean"), M["rows"].get("gap_mean")),
        "tilt_deg": (T["rows"].get("tilt_deg"), M["rows"].get("tilt_deg")),
        "start_sd": (T["rows"].get("start_sd"), M["rows"].get("start_sd")),
        "frac_off_sd": (_g(T["fractions"], "num_off", stat="sd"), _g(M["fractions"], "num_off", stat="sd")),
        "frac_gap": (_g(T["fractions"], "gap_num"), _g(M["fractions"], "gap_num")),
        "frac_bar_tilt": (_g(T["fractions"], "bar_tilt", stat="mean"), _g(M["fractions"], "bar_tilt", stat="mean")),
        "sup_size": (_g(T["loose"], "sup", "size"), _g(M["loose"], "sup", "size")),
        "sup_raise": (_g(T["loose"], "sup", "raise"), _g(M["loose"], "sup", "raise")),
        "sup_gap": (_g(T["loose"], "sup", "gapx"), _g(M["loose"], "sup", "gapx")),
        "sub_size": (_g(T["loose"], "sub", "size"), _g(M["loose"], "sub", "size")),
        "sub_raise": (_g(T["loose"], "sub", "raise"), _g(M["loose"], "sub", "raise")),
        "root_tick": (_g(T["loose"], "root", "tick"), _g(M["loose"], "root", "tick")),
        "root_tilt": (_g(T["loose"], "root", "bar_tilt"), _g(M["loose"], "root", "bar_tilt")),
        "root_h": (_g(T["loose"], "root", "height_ratio"), _g(M["loose"], "root", "height_ratio")),
        "mat_col_sd": (_g(T["loose"], "matrix", "col_sd"), _g(M["loose"], "matrix", "col_sd")),
        "mat_row_sd": (_g(T["loose"], "matrix", "row_sd"), _g(M["loose"], "matrix", "row_sd")),
    }
    out = {}
    for k, (t, m) in pairs.items():
        t = float("nan") if t is None else float(t)
        m = float("nan") if m is None else float(m)
        # angles: error in degrees relative to 3 degrees; others relative
        rel = abs(m - t) / 3.0 if "tilt" in k else abs(m - t) / max(abs(t), 1e-6)
        out[k] = {"target": round(t, 4), "generated": round(m, 4), "rel_err": round(rel, 3) if np.isfinite(rel) else None}
    return out


INLINE = ["由 $\\cos\\varphi_{0} = \\frac{1}{2}$ 得 $\\varphi_{0} = \\frac{\\pi}{3}$，",
          "能量 $E = \\frac{1}{2}kA^{2}$，相距 $\\frac{\\lambda}{2}$，",
          "所以 $x = \\frac{a+b}{2}$ 且 $y = \\frac{3}{4}$，"]


def choose_inline(prof, paper, seed=4000):
    """Fractions inside a line of text: display size or TeX's inline size, whichever is closer
    (median height over the person's Chinese character height) to the person's own inline
    fractions. Both are measured with the same detector (p3.fractions), which misses very small
    fractions (bar under 3 mm) on both sides."""
    import pickle
    from p1.page import DPI
    from p3.fractions import find_fractions, inline_heights
    mm = 25.4 / DPI
    hc = prof.kit["paper"].get("hc_mm", 4.6)
    if not os.path.exists(prof.P.pages):           # a preset (P10): no real pages; TeX's inline size
        return "text", {"n_real": 0}
    real = inline_heights(pickle.load(open(prof.P.pages, "rb")), pickle.load(open(prof.P.chars, "rb")))
    if len(real) < 5:
        return "display", {"n_real": len(real)}
    res = {"real": float(np.median(real)) / hc, "n_real": len(real)}
    for mode in ("text", "display"):
        h = []
        for k in range(4):
            page = prof.page(seed + k, paper)
            page.inline_frac = mode
            for t in INLINE:
                g0 = len(page.glyphs)
                try:
                    page.line(t, 0.0)
                except (KeyError, ValueError):
                    continue
                S = [q * mm for g in page.glyphs[g0:] if g["kind"] == "math" for q in g["strokes"]]
                h += [f["frac_h"] for f in find_fractions(S)]
        res[mode] = float(np.median(h)) / hc if h else float("nan")
        res[f"n_{mode}"] = len(h)
    d = {m: abs(np.log(res[m] / res["real"])) for m in ("text", "display") if np.isfinite(res[m])}
    return (min(d, key=d.get) if d else "display"), res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--rounds", type=int, default=6)
    ap.add_argument("--seed", type=int, default=300)
    ap.add_argument("--inline-only", action="store_true", help="keep calib.json, only (re)choose the inline fraction size")
    a = ap.parse_args()
    from p3.write import Profile
    prof = Profile(a.name, use_calib=False)
    T = json.load(open(prof.P.targets))
    pen_px = T.get("pen_px", 4.0)
    prof.ensure(set("".join(TEXTS + INLINE)))
    paper = "ruled_cream" if np.isfinite(prof.kit["paper"].get("spacing_mm", float("nan"))) else "blank"
    cpath = os.path.join(prof.P.d, "calib.json")
    if a.inline_only:
        prof.calib = json.load(open(cpath))
        prof.calib["inline_frac"], info = choose_inline(prof, paper)
        prof.calib["inline_info"] = info
        json.dump(prof.calib, open(cpath, "w"), indent=1)
        print("inline fractions:", prof.calib["inline_frac"], info)
        return
    irr, loose = copy.deepcopy(PRIOR_IRREG), copy.deepcopy(PRIOR_LOOSE)
    hist = []
    for r in range(a.rounds + 1):
        prof.calib = {"irreg": irr, "loose": loose, "pen_px": pen_px}
        M = measure(prof, paper, a.seed + 1000 * r)
        e = errors(T, M)
        hist.append({"round": r, "irreg": copy.deepcopy(irr), "loose": copy.deepcopy(loose), "errors": e})
        ok = [v["rel_err"] for v in e.values() if v["rel_err"] is not None]
        print(f"round {r}: median rel err {np.median(ok):.3f}, mean (capped at 1) {np.mean(np.minimum(ok, 1)):.3f}; " +
              " ".join(f"{k}={v['generated']}/{v['target']}" for k, v in e.items()), flush=True)
        if r < a.rounds:
            irr, loose = update(irr, loose, T, M)
    # keep the round with the smallest median error
    score = lambda h: float(np.mean([min(v["rel_err"], 1.0) for v in h["errors"].values() if v["rel_err"] is not None]))
    best = min(hist[1:] or hist, key=score)
    calib = {"irreg": best["irreg"], "loose": best["loose"], "pen_px": pen_px, "round": best["round"]}
    prof.calib = dict(calib)
    calib["inline_frac"], calib["inline_info"] = choose_inline(prof, paper)
    print("inline fractions:", calib["inline_frac"], calib["inline_info"])
    json.dump(calib, open(os.path.join(prof.P.d, "calib.json"), "w"), indent=1)
    json.dump(hist, open(os.path.join(prof.P.runs, "calib.json"), "w"), indent=1)
    print("kept round", best["round"])


if __name__ == "__main__":
    main()
