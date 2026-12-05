"""P10 step 2: build each preset as a profile the page writer reads (data/p3/preset_<name>/), in the
same format p3.auto makes from a person's PDFs, so p3.write / p3.calibrate work unchanged.

A preset is a blend of its three CASIA source writers (p10.select), and never one of them:
  Chinese     SDT (base model, not fine-tuned) with 15 style references, 5 from each writer
  letters, digits   SDT English with 15 references, 5 from each writer; the drafts the recogniser
              reads become the preset's own letters and digits (guarded warp pool, as for a person)
  symbols     each operator from ONE of the three writers (drawn once per preset, so a page is
              consistent), guarded warp pool; the rest from the MathWriting pool as for everyone
  page style  slant, aspect, digit size/offset, gaps: measured on the three writers' text lines
              together (B2 page-style vector); the irregularity targets likewise (p3.irregular), then
              p3.calibrate fits the writer's knobs to them
  size, pen   the preset's own: character height on the rulings and pen width (KNOBS)

  python -m p10.build [--only neat ...]      # GPU machine (FN_SDT); then p3.calibrate --name preset_<name>
"""
import argparse
import json
import os
import pickle
from collections import defaultdict

import numpy as np

SOURCES = "data/p10/sources.pkl"
# hc_over_spacing: Chinese height / ruling spacing (people: ~0.55-0.8); pen in px at 300 dpi
KNOBS = {"neat": {"hc": 0.62, "pen": 3.4}, "hurried": {"hc": 0.70, "pen": 4.0}, "round": {"hc": 0.66, "pen": 4.6},
         "tall": {"hc": 0.68, "pen": 3.6}, "wide": {"hc": 0.60, "pen": 4.0}, "slanted": {"hc": 0.64, "pen": 3.8},
         "cursive": {"hc": 0.66, "pen": 3.8}, "upright": {"hc": 0.62, "pen": 4.2}, "big": {"hc": 0.80, "pen": 4.4},
         "small": {"hc": 0.48, "pen": 3.0},
         "neat_slim": {"hc": 0.58, "pen": 3.1}, "neat_round": {"hc": 0.64, "pen": 4.2},
         "neat_slant": {"hc": 0.62, "pen": 3.6}, "neat_square": {"hc": 0.66, "pen": 3.9},
         # neatest: letters and digits sampled closer to the model's mean (temp), more drafts, only the surest
         "neatest": {"hc": 0.66, "pen": 3.6, "temp": 0.25, "en_variants": 16, "en_keep_p": 0.9}}
SPACING_MM = 8.0


def _norm(strokes):
    """CASIA tablet units -> mm-like units with the character about 6 high (glyph pools rescale anyway)"""
    P = np.concatenate(strokes)
    h = max(np.ptp(P[:, 1]), np.ptp(P[:, 0]), 1e-6)
    return [(np.asarray(s, np.float64) - P.min(0)) * (6.0 / h) for s in strokes]


def digit_gap(rows, rel_h):
    """gap between two digits of one number, in Chinese heights (p3.write own_digit_gap's unit)"""
    by = defaultdict(list)
    for r in rows:
        by[(r["page"], r["line"])].append(r)
    g = []
    for rs in by.values():
        rs.sort(key=lambda r: r["pos"])
        for a, b in zip(rs, rs[1:]):
            if a["kind"] == "digit" and b["kind"] == "digit" and b["pos"] == a["pos"] + 1:
                hd = 0.5 * (a["h"] + b["h"])
                if hd > 0:
                    g.append((b["x0"] - a["x1"]) / hd)
    return float(np.median(g)) * rel_h if len(g) >= 10 else None


BRACKETS = set("()[]{}<>")   # a writer's quick bracket warps into a "u" or "c": the MathWriting pool's
MIN_STROKES = {"=": 2, "≠": 2, "≈": 2, "≤": 2, "≥": 2, "÷": 3, "±": 2, "×": 2, "+": 2}


def symbols(W, rng, rec, cls):
    """each operator from one of the three writers: among those whose sample has the usual number of
    strokes (an "=" written in one joined stroke reads as z), one at random; none -> MathWriting pool"""
    from p3.auto import OPS
    from p3.generate import guarded_pool
    kit_ops, kit_ops_latex = [], []
    for c, (page_ch, latex) in OPS.items():
        if c.isascii() and c.isalnum() or c in BRACKETS:
            continue
        cand = [(wr, s) for wr in W for x, s in wr["sym"] if x == c]
        if not cand:
            continue
        n = [len(s) for _, s in cand]
        usual = max(MIN_STROKES.get(c, 1), int(np.median(n)))
        ok = [s for _, s in cand if len(s) >= usual] if c in MIN_STROKES else [s for _, s in cand if len(s) == int(np.median(n))]
        if not ok:
            continue
        s = _norm(ok[rng.integers(len(ok))])
        kit_ops.append((page_ch, s))
        kit_ops_latex.append((latex, s))
    return kit_ops, kit_ops_latex, guarded_pool(kit_ops, rec, cls, rng)


def redo_symbols(name, src, a):
    """only the operators, keeping the generated glyph library"""
    from bench.b2_pot import load_recog
    from p3.auto import OPS
    rng = np.random.default_rng(sum(map(ord, name)) * 7919 + 1)
    W = [src["writers"][w] for w in src["groups"][name]]
    d = f"data/p3/preset_{name}"
    kit, gen = pickle.load(open(f"{d}/kit.pkl", "rb")), pickle.load(open(f"{d}/gen.pkl", "rb"))
    rec, cls = load_recog(a.recog)
    kit["kit_ops"], kit["kit_ops_latex"], gen["ops_warp"] = symbols(W, rng, rec, cls)
    lat = {pc: latex for pc, latex in OPS.values()}
    gen["ops_latex"] = {lat[c]: v for c, v in gen["ops_warp"].items() if c in lat}
    pickle.dump(kit, open(f"{d}/kit.pkl", "wb"))
    pickle.dump(gen, open(f"{d}/gen.pkl", "wb"))
    print(name, "operators:", "".join(sorted(gen["ops_warp"])), flush=True)


def build(name, src, a):
    import torch
    from bench.b1_cross import render
    from bench.b2_pot import load_recog
    from p2.generate import filter_variants, load_sdt, run
    from p2.pools import ALNUM
    from p2.user import page_style
    from p3.auto import OPS
    from p3.generate import guarded_pool
    from p3.irregular import row_stats
    from bench.b1_cross import EN
    rng = np.random.default_rng(sum(map(ord, name)) * 7919)
    ws = src["groups"][name]
    W = [src["writers"][w] for w in ws]
    d = f"data/p3/preset_{name}"
    os.makedirs(d, exist_ok=True)
    # ---- Chinese style references: 5 per writer
    kit_zh = []
    for wr in W:
        idx = rng.choice(len(wr["zh"]), 5, replace=False)
        kit_zh += [(wr["zh"][i][0], _norm(wr["zh"][i][1])) for i in idx]
    order = rng.permutation(15)
    kit_zh = [kit_zh[i] for i in order]
    zh_style = np.stack([render(s, width=1) for _, s in kit_zh]).astype(np.uint8)
    # ---- letters and digits from SDT English, styled by the three writers' letters and digits
    refs = []
    for wr in W:
        al = wr["alnum"]
        idx = rng.choice(len(al), 5, replace=False)
        refs += [_norm(al[i][1]) for i in idx]
    en_style = np.stack([render(s, width=1) for s in refs]).astype(np.uint8)
    en_content = pickle.load(open(f"{EN}/English_content.pkl", "rb"))
    en_chars = sorted(c for c in ALNUM if c in en_content)
    en = load_sdt("configs/English_CASIA.yml", "data/sdt_en/checkpoint-iter91999.pth")
    out = {"x": {"cjk": {}, "en": {c: [] for c in en_chars}}}
    kn = KNOBS[name]
    for v in range(kn.get("en_variants", 8)):
        for c, s in run(en, en_style, en_content, en_chars, kn.get("temp", 0.45), 120, seed=v).items():
            out["x"]["en"][c].append(s)
    del en
    torch.cuda.empty_cache()
    filter_variants(out, a.recog, keep_p=kn.get("en_keep_p", 0.5), top1=True)
    gen_en = out["x"]["en"]
    kit_digits = [(c, s) for c in "0123456789" for s in gen_en.get(c, [])[:3]]
    kit_letters = [(c, s) for c in en_chars if not c.isdigit() for s in gen_en.get(c, [])[:3]]
    rec, cls = load_recog(a.recog)
    own_warp = guarded_pool(kit_digits + kit_letters, rec, cls, rng)
    # ---- symbols: each from one of the three writers
    kit_ops, kit_ops_latex, ops_warp = symbols(W, rng, rec, cls)
    lat = {pc: latex for pc, latex in OPS.values()}
    # ---- page style and irregularity targets from the three writers' text lines together
    # each writer's lines stay apart: (page, line) numbers repeat across writers
    rows = [dict(r, page=(r["writer"], r["page"])) for wr in W for r in wr["rows"]]
    st = page_style(rows, shrink=False)
    gd = digit_gap(rows, st.get("rel_h_digit", 0.7))
    if gd is not None:
        st["gap_dd"] = gd
    by = defaultdict(list)
    for r in rows:
        by[(r["writer"], r["page"], r["line"])].append(r)
    for k in by:
        by[k].sort(key=lambda r: r["pos"])
    targets = {"rows": row_stats(by), "fractions": {"n": 0}, "loose": {"sup": {}, "sub": {}, "root": {}, "matrix": {}}, "pen_px": KNOBS[name]["pen"],
               "source_writers": ws}
    hc = KNOBS[name]["hc"]
    kit = {"zh_style": zh_style, "kit_zh": kit_zh, "kit_digits": kit_digits, "kit_box_digits": kit_digits,
           "kit_line_digits": [], "kit_letters": kit_letters, "kit_ops": kit_ops, "kit_ops_latex": kit_ops_latex,
           "style": st,
           "paper": {"hc_over_spacing": hc, "bottom_above_rule": 0.08, "spacing_mm": SPACING_MM,
                     "start_offset_mm": 2.0, "n_rows": 0, "hc_mm": hc * SPACING_MM},
           "kit_rows": [], "held_rows": [], "lines": {"ln": [], "ho": []}, "missing": [], "held_chars": {}, "files": [],
           "preset": {"name": name, "zh": src["names"][name], "source_writers": ws}}
    gen = {"cjk": {}, "en": gen_en, "own_cjk": {}, "own_warp": own_warp, "ops_warp": ops_warp,
           "ops_latex": {lat[c]: v for c, v in ops_warp.items() if c in lat}, "words": {}, "label_scale": {}}
    pickle.dump(kit, open(f"{d}/kit.pkl", "wb"))
    pickle.dump(gen, open(f"{d}/gen.pkl", "wb"))
    json.dump(targets, open(f"{d}/targets.json", "w"), indent=1)
    print(f"{name}: writers {ws}; letters/digits {len(own_warp)} classes; operators {''.join(sorted(ops_warp))}; "
          f"slant {st.get('slant_cjk', float('nan')):.1f}, aspect {st.get('aspect_cjk', float('nan')):+.2f}; "
          f"rows {targets['rows'].get('n_rows')}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--recog", default="runs/b2/recog.pt")
    ap.add_argument("--symbols-only", action="store_true", help="redo the operators, keep everything else")
    a = ap.parse_args()
    src = pickle.load(open(SOURCES, "rb"))
    for name in src["groups"]:
        if a.only and name not in a.only:
            continue
        (redo_symbols if a.symbols_only else build)(name, src, a)


if __name__ == "__main__":
    main()
