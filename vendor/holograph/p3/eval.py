"""P3 automatic evaluation against a sheet user's held-out lines (never used for generation).

  identity  the B2 text-line discriminator's set encoder (as p2.eval): embedding of the user's real
            held-out Chinese, against an A32 page composed from (a) the user's sheet kit and (b) each
            of the 60 P2 users' kits (the same CASIA writer excluded). Rank of (a) among them for the
            page's Chinese set and for its digit set (0 = closest, 0.5 = random).
            For simulated users the P2 page of the same writer (kit: 2 natural pages) is ranked the
            same way, as a reference for how much the short sheet loses.
  style     page-style vector of the generated held-out lines (mine / other) against the real lines.
  Sheet-size ablation: users "<writer>@zh<k>" (p3.ingest --zh-k) have only the first k boxed
            Chinese characters; their ranks give the curve over k.

  PYTHONPATH=.pylib <hw venv python> -m p3.eval --users C010 C031 C052   # -> runs/p3/eval.json
"""
import argparse
import json
import os
import pickle

import numpy as np
import torch
import torch.nn.functional as F

from p2.eval import fixed_set
from p2.page import compose


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", nargs="+", required=True)
    ap.add_argument("--disc", default="runs/b2/disc_text.pt")
    ap.add_argument("--reps", type=int, default=8)
    ap.add_argument("--out", default="runs/p3/eval.json")
    ap.add_argument("--users-file", default="data/p3/users.pkl")
    ap.add_argument("--gen-file", default="data/p3/gen.pkl")
    args = ap.parse_args()
    from bench.b1_style2 import SetEncoder
    dev = "cuda"
    enc = SetEncoder().to(dev)
    enc.load_state_dict(torch.load(args.disc, map_location=dev, weights_only=False)["model"])
    enc.eval()
    p2_users = pickle.load(open("data/p2/users.pkl", "rb"))
    p2_gen = pickle.load(open("data/p2/gen.pkl", "rb"))
    p3_users = pickle.load(open(args.users_file, "rb"))
    p3_gen = pickle.load(open(args.gen_file, "rb"))
    if args.users == ["all"]:
        args.users = sorted(w for w in p3_users if w in p3_gen)
    mw_sel = pickle.load(open("data/p1/mw_symbols_sel.pkl", "rb"))
    rng = np.random.default_rng(0)

    @torch.no_grad()
    def emb(sets, script):
        return F.normalize(enc(torch.tensor(np.stack(sets), device=dev), script).float().mean(0), dim=0)

    def page_embs(glyphs):
        zh = [g["strokes"] for g in glyphs if g["kind"] == "cjk"]
        dg = [g["strokes"] for g in glyphs if g["kind"] == "digit"]
        return (emb([fixed_set(zh, zh, 20, rng) for _ in range(args.reps)], "zh"),
                emb([fixed_set(dg, zh, 10, rng) for _ in range(args.reps)], "en"))
    print("composing the 60 P2 pages", flush=True)
    cand = {w: page_embs(compose(p2_users[w], p2_gen[w], mw_sel, "p2", seed=int(w[1:]))) for w in sorted(p2_users)}
    res = {"users": {}}
    for u in args.users:
        U = p3_users[u]
        hz = U["held_zh"]
        Z = emb([fixed_set(hz, hz, 20, rng) for _ in range(args.reps)], "zh")
        mine = page_embs(compose(U, p3_gen[u], mw_sel, "p2", seed=7))
        base = u.split("@")[0]                # "<writer>@zh<k>": ablation kit of that writer
        others = [w for w in cand if w != base]

        def rank(e, k):
            s = float(e[k] @ Z)
            return float(np.mean([float(cand[w][k] @ Z) > s for w in others]))
        r = {"n_held_zh": len(hz), "rank_zh": rank(mine, 0), "rank_digits": rank(mine, 1)}
        if base in cand:                      # simulated user: the P2 kit of the same writer
            r["p2_kit_rank_zh"] = rank(cand[base], 0)
            r["p2_kit_rank_digits"] = rank(cand[base], 1)
        hs = U["held_style"]
        r["held_style"] = {k: hs.get(k) for k in ("raw_rel_h_digit", "raw_gap_cjk", "raw_slant_cjk", "raw_slant_digit")}
        r["kit_style"] = {k: U["style"][k] for k in ("rel_h_digit", "gap_cjk", "slant_cjk", "slant_digit")}
        res["users"][u] = r
        print(u, json.dumps(r, ensure_ascii=False), flush=True)
    for k in ("rank_zh", "rank_digits", "p2_kit_rank_zh", "p2_kit_rank_digits"):
        v = [r[k] for r in res["users"].values() if k in r]
        if v:
            res[f"mean_{k}"] = float(np.mean(v))
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    old = json.load(open(args.out)) if os.path.exists(args.out) else {"users": {}}
    old["users"].update(res["users"])
    old.update({k: v for k, v in res.items() if k != "users"})
    json.dump(old, open(args.out, "w"), indent=1, ensure_ascii=False)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
