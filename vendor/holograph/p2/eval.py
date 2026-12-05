"""P2 v1 evaluation on the 60 simulated users (unseen by every model).

For each user and mode (p1v3, p2_nostyle, p2) one A32 page is composed, and from the placed glyphs:

  consistency  the B2 text-line discriminator (bench.b2_disc_text): cosine between the page's Chinese
               set (20 glyphs) and digit set (10 glyphs), mean of 8 draws. References: the user's
               real held-out pages ("real": their own Chinese and digits) and a mismatched pair
               ("mismatch": their real Chinese, another user's real digits).
               AUC(real vs X): 0.5 = as consistent as a real person's page, higher = less.
  identity     the page's digits against the user's real held-out Chinese: rank of the true user
               among the 60 (0 = best, 0.5 = random).
  legibility   the character recogniser (bench.b2_pot) on each glyph, box-normalised as in training:
               Chinese top-1; digits and letters: the intended class gets p >= 0.05.

Each glyph set is rendered at a fixed scale that puts the set's median Chinese height at the
discriminator's training scale, so relative size (digits vs Chinese) is kept.

  python -m p2.eval            # -> runs/p2/eval_v1.json, runs/p2/page_<user>_<mode>.png
"""
import argparse
import json
import os
import pickle

import numpy as np
import torch
import torch.nn.functional as F

from bench.b1_cross import render
from bench.b2_disc import SIZE, auc, render_fixed
from p2.page import compose

MODES = ("p1v3", "p2_nostyle", "p2", "p2_nowarp")
MODE_ARGS = {"p1v3": ("p1v3", {}), "p2_nostyle": ("p2_nostyle", {}), "p2": ("p2", {}),
             "p2_nowarp": ("p2", {"warp_amp": 0.0, "warp_pool": False})}


def fixed_set(strokes_list, zh_ref, n, rng, replace_ok=True):
    """Render n glyphs at the scale that puts median Chinese height (of zh_ref) at 0.45 * SIZE."""
    hc = np.median([np.ptp(np.concatenate(s)[:, 1]) for s in zh_ref])
    px = 0.45 * SIZE / hc
    idx = rng.choice(len(strokes_list), n, replace=len(strokes_list) < n)
    return np.stack([render_fixed(strokes_list[i], px) for i in idx])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--disc", default="runs/b2/disc_text.pt")
    ap.add_argument("--recog", default="runs/b2/recog.pt", help="the recogniser that filtered SDT variants")
    ap.add_argument("--recog-eval", default="runs/b2/recog_eval.pt", help="independent recogniser (other writers, ResNet)")
    ap.add_argument("--reps", type=int, default=8)
    ap.add_argument("--pages-for", nargs="*", default=["C001", "C010", "C027"])
    ap.add_argument("--out", default="runs/p2/eval_v1.json")
    ap.add_argument("--gen", default="data/p2/gen.pkl")
    args = ap.parse_args()
    os.makedirs("runs/p2", exist_ok=True)
    users = pickle.load(open("data/p2/users.pkl", "rb"))
    gen = pickle.load(open(args.gen, "rb"))
    mw_sel = pickle.load(open("data/p1/mw_symbols_sel.pkl", "rb"))
    from bench.b1_style2 import SetEncoder
    from bench.b2_pot import Recog
    dev = "cuda"
    enc = SetEncoder().to(dev)
    enc.load_state_dict(torch.load(args.disc, map_location=dev, weights_only=False)["model"])
    enc.eval()
    ck = torch.load(args.recog, map_location=dev, weights_only=False)
    cls = {c: i for i, c in enumerate(ck["classes"])}
    rec = Recog(len(cls)).to(dev)
    rec.load_state_dict(ck["model"])
    rec.eval()
    ws = sorted(users)
    pages = {}
    for w in ws:
        for m in MODES:
            png = f"runs/p2/page_{w}_{m}.png" if w in args.pages_for else None
            mode, kw = MODE_ARGS[m]
            pages[(w, m)] = compose(users[w], gen[w], mw_sel, mode, seed=int(w[1:]), out_png=png, **kw)
        print("composed", w, flush=True)

    @torch.no_grad()
    def emb(sets, script):
        return enc(torch.tensor(np.stack(sets), device=dev), script).float()

    # consistency
    rng = np.random.default_rng(0)
    real_ok = [w for w in ws if len(users[w]["held_digits"]) >= 5 and len(users[w]["held_zh"]) >= 40]
    cons = {k: {} for k in MODES + ("real", "mismatch")}
    zh_real_emb = {}
    for w in ws:
        hz = users[w]["held_zh"]
        zr = [fixed_set(hz, hz, 20, rng) for _ in range(args.reps)]
        zh_real_emb[w] = emb(zr, "zh")
        if w in real_ok:
            dr = [fixed_set([s for _, s in users[w]["held_digits"]], hz, 10, rng) for _ in range(args.reps)]
            cons["real"][w] = float((zh_real_emb[w] * emb(dr, "en")).sum(1).mean())
            o = real_ok[(real_ok.index(w) + 1 + rng.integers(0, len(real_ok) - 1)) % len(real_ok)]
            do = [fixed_set([s for _, s in users[o]["held_digits"]], users[o]["held_zh"], 10, rng)
                  for _ in range(args.reps)]
            cons["mismatch"][w] = float((zh_real_emb[w] * emb(do, "en")).sum(1).mean())
    page_dg_emb = {}
    for (w, m), gl in pages.items():
        zh = [g["strokes"] for g in gl if g["kind"] == "cjk"]
        dg = [g["strokes"] for g in gl if g["kind"] == "digit"]
        ez = emb([fixed_set(zh, zh, 20, rng) for _ in range(args.reps)], "zh")
        ed = emb([fixed_set(dg, zh, 10, rng) for _ in range(args.reps)], "en")
        cons[m][w] = float((ez * ed).sum(1).mean())
        page_dg_emb[(w, m)] = ed.mean(0)
    res = {"n_users": len(ws), "n_real": len(real_ok), "consistency": {}, "identity": {}}
    real = np.array([cons["real"][w] for w in real_ok])
    bs = np.random.default_rng(1)
    for k in MODES + ("mismatch",):
        v = np.array([cons[k][w] for w in real_ok])
        boots = [auc(real[i], v[i]) for i in (bs.integers(0, len(v), len(v)) for _ in range(1000))]
        res["consistency"][k] = {"mean_cos": float(v.mean()), "auc_real_vs": auc(real, v),
                                 "ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]}
    res["consistency"]["real"] = {"mean_cos": float(real.mean())}
    for a, b in (("p2", "p1v3"), ("p2", "p2_nostyle"), ("p2_nostyle", "p1v3"), ("p2", "p2_nowarp")):
        d = np.array([cons[a][w] - cons[b][w] for w in ws])
        boots = [d[bs.integers(0, len(d), len(d))].mean() for _ in range(2000)]
        res["consistency"][f"{a}-{b}"] = {"diff_cos": float(d.mean()),
                                          "ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]}
    # identity: page digits vs every user's real Chinese
    Zr = torch.stack([F.normalize(zh_real_emb[w].mean(0), dim=0) for w in ws])
    for m in MODES:
        D = torch.stack([F.normalize(page_dg_emb[(w, m)], dim=0) for w in ws])
        S = (D @ Zr.T).cpu().numpy()           # row: page of user i, col: real Chinese of user j
        ranks = [(S[i] > S[i, i]).sum() / (len(ws) - 1) for i in range(len(ws))]
        res["identity"][m] = {"rank": float(np.mean(ranks)), "top1": float(np.mean([r == 0 for r in ranks]))}
    # page-level style: the page's own style vector (measured like the kit's) against the user's
    # real held-out pages
    from bench.b2_text import char_features
    from p2.user import page_style
    feats = ("rel_h_digit", "base_off_digit", "gap_cjk", "gap_digit", "slant_cjk", "slant_digit")
    res["style"] = {}
    for m in MODES:
        got = {f: [] for f in feats}
        for w in ws:
            rows = []
            for i, g in enumerate(pages[(w, m)]):
                if g["kind"] not in ("cjk", "digit"):
                    kd = "other"
                else:
                    kd = g["kind"]
                c = char_features(g["strokes"])
                rows.append({**c, "kind": kd, "top1": True, "logp": 0.0, "page": 0, "line": g["line"], "pos": i})
            ps = page_style(rows, shrink=False)
            hs = users[w]["held_style"]
            for f in feats:
                if hs.get(f"n_{f}", 0) >= 3 and np.isfinite(ps[f"raw_{f}"]):
                    got[f].append((ps[f"raw_{f}"], hs[f"raw_{f}"]))
        e = {}
        for f, v in got.items():
            a = np.array(v)
            e[f] = {"n": len(a), "mae": float(np.abs(a[:, 0] - a[:, 1]).mean()),
                    "r_page_real": float(np.corrcoef(a[:, 0], a[:, 1])[0, 1]) if len(a) > 5 and a[:, 0].std() > 0 else None,
                    "page_median": float(np.median(a[:, 0])), "real_median": float(np.median(a[:, 1]))}
        res["style"][m] = e
    # legibility: the filtering recogniser (biased upwards for SDT glyphs) and the independent one
    from bench.b2_pot import load_recog
    recs = {"filter_recog": (rec, cls)}
    if os.path.exists(args.recog_eval):
        recs["independent_recog"] = load_recog(args.recog_eval, dev)
    for rname, (rm, rc) in recs.items():
        res[rname] = {}
        for m in MODES:
            acc = {"cjk": [], "digit": [], "latin": []}
            imgs, labs, kinds = [], [], []
            for w in ws:
                for g in pages[(w, m)]:
                    if g["kind"] in acc and g["ch"] in rc:
                        imgs.append(render(g["strokes"]))
                        labs.append(rc[g["ch"]])
                        kinds.append(g["kind"])
            with torch.no_grad():
                lp = torch.cat([F.log_softmax(rm(torch.tensor(np.stack(imgs[a:a + 2048]), device=dev)).float(), 1)
                                for a in range(0, len(imgs), 2048)]).cpu().numpy()
            for i, (y, kd) in enumerate(zip(labs, kinds)):
                acc[kd].append(lp[i].argmax() == y if kd == "cjk" else lp[i, y] >= np.log(0.05))
            res[rname][m] = {k: float(np.mean(v)) for k, v in acc.items() if v}
    for k, v in res.items():
        if isinstance(v, dict):
            print(k, json.dumps(v, indent=1, ensure_ascii=False))
    json.dump({**res, "per_user": {k: v for k, v in cons.items()}}, open(args.out, "w"), indent=1, ensure_ascii=False)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
