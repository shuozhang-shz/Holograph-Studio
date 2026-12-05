"""P6 pass line "formulas as readable as before": the person's handwriting with the TeX layout against
the same with the P5 mathtext layout, and the real ink, read by the MathWriting recogniser.

  python -m p6.recog_eval --name me_auto --n 400 --out runs/p6/recog_eval.json      (GPU)

Formulas: MathWriting test set, random.Random(1).sample like p1.eval_formulas / p2.formula_eval.
Each is written by the person's formula writer (p3.write Profile page, tidy: messy 0, and at the
person's own irregularity: messy 1) once with ENGINE "mathtext" and once with "tex". A formula
counts only where both engines can write it (and the share each engine cannot write is reported:
mathtext has no arrays, \\text, ...). Paired bootstrap of the ExpRate differences; by formula type
as in P2.
"""
import argparse
import json
import random
import warnings

import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--data", default="data/mw_graves.pkl")
    ap.add_argument("--recog", default="runs/recog_mw/best.pt")
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--messy", type=float, nargs="+", default=[0.0, 1.0])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import pickle
    import torch
    import p1.formula
    from p1.eval_formulas import join, to_seq
    from p2.formula_eval import GREEK
    from p3.write import Profile
    from p6 import texmath
    from recog.model import Recognizer
    from recog.train import exprate
    warnings.filterwarnings("ignore")
    data = pickle.load(open(a.data, "rb"))
    vocab, std = data["vocab"], data["std"]
    items = random.Random(1).sample(data["test"], a.n)
    latexes = [join([vocab[t] for t in ids]) for ids, _ in items]
    texmath.prefetch(latexes)
    res = {"n": a.n}
    ck = torch.load(a.recog, map_location="cuda", weights_only=False)
    model = Recognizer(len(ck["vocab"]) + 2).to("cuda")
    model.load_state_dict(ck["model"])
    for messy in a.messy:
        prof = Profile(a.name, messy=(messy, messy))
        page = prof.page(5, "ruled_cream")
        w = page.math
        cannot = {"mathtext": 0, "tex": 0}
        real, fakes = [], {"mathtext": [], "tex": []}
        for k, ((ids, seq), latex) in enumerate(zip(items, latexes)):
            got = {}
            for eng in ("mathtext", "tex"):
                p1.formula.ENGINE = eng
                w.rng.seed(k)
                try:
                    if eng == "mathtext":
                        p1.formula.layout_any_mathtext(latex, 62)       # must lay out without falling back
                    elif "error" in texmath.default().entry(latex):
                        raise ValueError
                    s, miss = w.strokes(latex, em=62)
                    if miss or not s:
                        raise ValueError
                    got[eng] = s
                except Exception:
                    cannot[eng] += 1
            if len(got) < 2:
                continue
            real.append((ids, seq))
            for eng, s in got.items():
                fakes[eng].append((ids, to_seq(s, std)))
        r = {"cannot": cannot, "scored": len(real)}
        preds = {}
        for name, xs in [("real", real)] + list(fakes.items()):
            er, ter, pr = exprate(model, xs, std, len(vocab) + 2, "cuda")
            r[name] = {"exprate": er, "ter": ter}
            preds[name] = pr
            print(f"messy {messy:g} {name:8s} ExpRate {er:.3f}  token error {ter:.3f}", flush=True)
        hit = {n: np.array([list(p) == list(i) for p, (i, _) in zip(preds[n], real)]) for n in preds}
        rng = np.random.default_rng(0)
        for x, y in (("tex", "mathtext"), ("tex", "real"), ("mathtext", "real")):
            d = hit[x].astype(float) - hit[y]
            bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(2000)]
            r[f"{x}-{y}"] = {"diff": float(d.mean()), "ci95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]}
            print(f"   {x}-{y}: {d.mean():+.3f} [{np.percentile(bs, 2.5):+.3f}, {np.percentile(bs, 97.5):+.3f}]", flush=True)
        toks = [set(vocab[t] for t in i if t < len(vocab)) for i, _ in real]
        types = {"fraction": lambda t: "\\frac" in t, "scripts": lambda t: "^" in t or "_" in t,
                 "root": lambda t: "\\sqrt" in t,
                 "big_operator": lambda t: bool(t & {"\\sum", "\\int", "\\prod", "\\lim", "\\iint", "\\oint"}),
                 "matrix": lambda t: "\\begin" in t or "\\\\" in t,
                 "greek": lambda t: bool(t & GREEK),
                 "relation": lambda t: bool(t & {"<", ">", "\\le", "\\ge", "\\leq", "\\geq", "\\neq", "\\ne",
                                                "\\approx", "\\equiv"}),
                 "arrow": lambda t: any("arrow" in x or x == "\\to" for x in t),
                 "flat": lambda t: not (t & {"\\frac", "^", "_", "\\sqrt", "\\sum", "\\int", "\\begin"})}
        r["by_type"] = {}
        for name, f in types.items():
            m = np.array([f(t) for t in toks])
            if m.sum() < 15:
                continue
            d = hit["tex"][m].astype(float) - hit["mathtext"][m]
            bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(2000)]
            ci = [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]
            r["by_type"][name] = {"n": int(m.sum()), **{n: float(hit[n][m].mean()) for n in hit},
                                  "tex-mathtext": float(d.mean()), "ci95": ci}
            print(f"   {name:13s} n {int(m.sum()):4d}  " + "  ".join(f"{n} {hit[n][m].mean():.3f}" for n in hit)
                  + f"   tex-mathtext {d.mean():+.3f} [{ci[0]:+.3f}, {ci[1]:+.3f}]", flush=True)
        print(f"   cannot write: {cannot}", flush=True)
        res[f"messy{messy:g}"] = r
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
