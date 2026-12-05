"""P2 pass line 3: are formulas written in a user's own glyphs as readable as real ink?

The P1 formula writer (TeX layout + one handwritten trajectory per symbol, p1.formula) is given a
per-user symbol pool:
  digits     the user's guarded warps of their kit digits (data/p2/gen.pkl "own_warp"); SDT English
             variants for missing classes
  letters    SDT English variants, style = the user's kit digits (all 62 alphanumerics)
  the rest   the default MathWriting selection, as P1
The same MathWriting test formulas as p1.eval_formulas (random.Random(1).sample, n 200) are dealt
round-robin to the 60 users and read by the P0 recogniser; real ink and the P1 default writer are
scored on the same formulas.

  gen   (GPU) SDT English, all alphanumerics, every user  -> data/p2/formula_gen.pkl
  eval  (GPU)                                           -> runs/p2/formula_eval.json
"""
import argparse
import json
from collections import OrderedDict
import pickle
import random
import warnings

import numpy as np
import torch

from p2.pools import ALNUM, user_pool

GREEK = {"\\" + g for g in "alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi "
         "rho sigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Phi Psi Omega".split()}


def gen(args):
    from bench.b1_cross import render
    from p2.generate import EN, USERS, filter_variants, load_sdt, run
    users = pickle.load(open(USERS, "rb"))
    en_content = pickle.load(open(f"{EN}/English_content.pkl", "rb"))
    en = load_sdt("configs/English_CASIA.yml", "data/sdt_en/checkpoint-iter91999.pth")
    chars = [c for c in ALNUM if c in en_content]
    out = {}
    for w in sorted(users):
        u = users[w]
        dg = [render(s, width=1) for _, s in u["kit_digits"]] or [render(s, width=1) for s in u["held_zh"][:15]]
        style = np.stack([dg[i % len(dg)] for i in range(15)]).astype(np.uint8)
        out[w] = {"cjk": {}, "en": {c: [] for c in chars}}
        for v in range(args.variants):
            for c, s in run(en, style, en_content, chars, 0.45, 120, seed=v).items():
                out[w]["en"][c].append(s)
    filter_variants(out, args.recog_filter, keep_p=args.keep_p, min_keep=2, top1=args.top1)
    pickle.dump(out, open("data/p2/formula_gen.pkl", "wb"))
    print("wrote data/p2/formula_gen.pkl")


def evaluate(args):
    from p1.eval_formulas import join, to_seq
    from p1.formula import Writer, hand_layout
    from recog.model import Recognizer
    from recog.train import exprate
    warnings.filterwarnings("ignore")
    hand_layout(0.7, 1.0, 1.0)
    data = pickle.load(open(args.data, "rb"))
    vocab, std = data["vocab"], data["std"]
    items = random.Random(1).sample(data[args.split], args.n)
    default = pickle.load(open(args.symbols, "rb"))
    users = pickle.load(open("data/p2/users.pkl", "rb"))
    g_all = pickle.load(open("data/p2/gen.pkl", "rb"))
    g_f = pickle.load(open("data/p2/formula_gen.pkl", "rb"))
    ws = sorted(users)
    p1 = Writer(default, seed=0)
    casia = pickle.load(open("data/p2/casia_alnum_pools.pkl", "rb"))
    cws = sorted(casia)
    variants = {"p2": (True, True), "p2_digits": (True, False), "p2_letters": (False, True)}
    real, fakes, failed, missing, per_user = [], {k: [] for k in ["p1", "casia_real", *variants]}, 0, 0, []
    for k, (ids, seq) in enumerate(items):
        latex = join([vocab[t] for t in ids])
        w = ws[k % len(ws)]
        try:
            got = {"p1": p1.strokes(latex)}
            cw = casia[cws[k % len(cws)]]
            got["casia_real"] = Writer({**default, **cw}, seed=k, slant=0.0).strokes(latex)
            for name, (dg, lt) in variants.items():
                wr = Writer(user_pool(default, g_all[w].get("own_warp", {}), users[w]["kit_digits"], g_f[w]["en"],
                                      dg, lt), seed=k, slant=0.0)
                got[name] = wr.strokes(latex)
        except Exception:
            failed += 1
            continue
        if any(m or not s for s, m in got.values()):
            missing += 1
            continue
        real.append((ids, seq))
        for name, (s, _) in got.items():
            fakes[name].append((ids, to_seq(s, std)))
        per_user.append(w)
    ck = torch.load(args.recog, map_location="cuda", weights_only=False)
    model = Recognizer(len(ck["vocab"]) + 2).to("cuda")
    model.load_state_dict(ck["model"])
    res = {"n": args.n, "failed": failed, "missing": missing, "scored": len(real)}
    preds = {}
    for name, xs in [("real", real)] + list(fakes.items()):
        er, ter, pr = exprate(model, xs, std, len(vocab) + 2, "cuda")
        res[name] = {"exprate": er, "ter": ter}
        preds[name] = pr
        print(f"{name:5s} ExpRate {er:.3f}  token error rate {ter:.3f}", flush=True)
    # paired bootstrap of the ExpRate differences
    hit = {n: np.array([list(p) == list(i) for p, (i, _) in zip(preds[n], real)]) for n in preds}
    rng = np.random.default_rng(0)
    for a, b in (("p2", "p1"), ("p2", "real"), ("p1", "real"), ("p2_digits", "p1"), ("p2_letters", "p1"),
                 ("casia_real", "p1"), ("p2", "casia_real"), ("p2_letters", "casia_real")):
        d = hit[a].astype(float) - hit[b]
        bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(2000)]
        res[f"{a}-{b}"] = {"diff": float(d.mean()), "ci95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]}
        print(f"{a}-{b}: {d.mean():+.3f} [{np.percentile(bs, 2.5):+.3f}, {np.percentile(bs, 97.5):+.3f}]")
    words = lambda t: " ".join(vocab[i] for i in t if i < len(vocab))
    res["examples"] = [{"user": u, "label": words(i), "real": words(a), "p1": words(b), "p2": words(c)}
                       for u, (i, _), a, b, c in list(zip(per_user, real, preds["real"], preds["p1"], preds["p2"]))[:40]]
    # by formula type (a formula can be in several)
    toks = [set(vocab[t] for t in i if t < len(vocab)) for i, _ in real]
    types = OrderedDict([
        ("fraction", lambda t: "\\frac" in t),
        ("scripts", lambda t: "^" in t or "_" in t),
        ("root", lambda t: "\\sqrt" in t),
        ("big_operator", lambda t: bool(t & {"\\sum", "\\int", "\\prod", "\\lim", "\\iint", "\\oint"})),
        ("matrix", lambda t: "\\begin" in t or "\\\\" in t),
        ("greek", lambda t: bool(t & GREEK)),
        ("relation", lambda t: bool(t & {"<", ">", "\\le", "\\ge", "\\leq", "\\geq", "\\neq", "\\ne", "\\approx", "\\equiv"})),
        ("arrow", lambda t: any("arrow" in x or x == "\\to" for x in t)),
        ("flat", lambda t: not (t & {"\\frac", "^", "_", "\\sqrt", "\\sum", "\\int", "\\begin"})),
    ])
    res["by_type"] = {}
    for name, f in types.items():
        m = np.array([f(t) for t in toks])
        if m.sum() < 15:
            continue
        e = {"n": int(m.sum())}
        for n in hit:
            v = hit[n][m].astype(float)
            b = [v[rng.integers(0, len(v), len(v))].mean() for _ in range(1000)]
            e[n] = [float(v.mean()), float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))]
        res["by_type"][name] = e
        print(f"{name:13s} n {e['n']:4d}  " + "  ".join(f"{n} {e[n][0]:.3f}" for n in hit), flush=True)
    json.dump(res, open(args.out, "w"), indent=1, ensure_ascii=False)
    print("wrote", args.out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["gen", "eval"])
    ap.add_argument("--variants", type=int, default=12)
    ap.add_argument("--recog-filter", default="runs/b2/recog.pt")
    ap.add_argument("--keep-p", type=float, default=0.5)
    ap.add_argument("--top1", action="store_true", default=True)
    ap.add_argument("--data", default="data/mw_graves.pkl")
    ap.add_argument("--recog", default="runs/recog_mw/best.pt")
    ap.add_argument("--symbols", default="data/p1/mw_symbols_all.pkl")
    ap.add_argument("--split", default="test")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default="runs/p2/formula_eval.json")
    args = ap.parse_args()
    {"gen": gen, "eval": evaluate}[args.cmd](args)


if __name__ == "__main__":
    main()
