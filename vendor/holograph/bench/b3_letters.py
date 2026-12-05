"""B3 (letters and digits): given k of a writer's own letters, write their 21 test characters.

Same test as B1: 137 writers unseen by SDT and by every encoder, TEST = "xyzabcnijkt0123456789",
own letters drawn from the writer's 41 non-test letters, scored by the v4 learned scorer at writer
level (rank of the true writer among the 137; 0 best, 0.5 random).

Methods, for each k:
  borrow        v6 encoder on the k letters -> nearest of 552 donors (41 letters each); copy the donor's real glyphs
  sdt_own       SDT with the k own letters as style references
  sdt_donor     SDT with the nearest donor's 15 letters as references
  sdt_mix       SDT with the k own letters, topped up to 15 with the nearest donor's letters (k < 15)
References (not methods):
  oracle_donor  the donor whose real test glyphs are closest to the writer's real ones in the *scorer's*
                space -- uses the answer, shows how good borrowing from this pool could get
  ceiling       the writer's own other letters (from score_all)

  python -m bench.b3_letters run --ks 1 3 5 10 15 40 --seeds 2
"""
import argparse
import json
import pickle

import numpy as np
import torch
import torch.nn.functional as F

from .b1_cross import EN, TEST, render, sdt_generate, sdt_model
from .b1_score import GlyphNet, glyph, load_all, score_all
from .b1_style2 import SetEncoder, non_test


@torch.no_grad()
def run(args):
    dev = "cuda"
    C, G, v1, latin = load_all(dev)
    zh_refs, en_refs = v1["zh_refs"], v1["en_refs"]
    test_w = sorted(v1["sdt_en_test_split"])
    donors = sorted(w for w, s in C["split"].items() if s == "train" and all(c in latin.get(w, {}) for c in TEST)
                    and all(c in C["zh_labels"][w] for c in zh_refs) and all(c in C["en_labels"][w] for c in en_refs))
    T = lambda x: torch.tensor(np.asarray(x), device=dev)
    enc = SetEncoder().to(dev)
    enc.load_state_dict(torch.load(args.encoder, map_location=dev, weights_only=False)["model"])
    enc.eval()
    sk = torch.load(args.scorer, map_location=dev, weights_only=False)
    scorer = GlyphNet().to(dev)
    scorer.load_state_dict(sk["model"])
    scorer.eval()
    sdt = sdt_model(args.sdt_en, "configs/English_CASIA.yml")
    content = pickle.load(open(f"{EN}/English_content.pkl", "rb"))
    print(f"{len(test_w)} test writers, {len(donors)} donors", flush=True)

    one = lambda arr: enc(T(arr[None]), "en")[0]
    d_en = torch.stack([one(C["en"][w][non_test(C, w)]) for w in donors])
    donor_refs = {w: C["en"][w][non_test(C, w)[:15]] for w in donors}

    # oracle donor: closest real test glyphs in the scorer's own space (writer-level mean vector)
    def wvec(ws):      # as score_all's writer level: normalised mean of the 21 glyph embeddings
        return torch.stack([F.normalize(scorer(T(np.stack([glyph(G, w, c) for c in TEST]))).mean(0), dim=0)
                            for w in ws])
    oracle = torch.argmax(wvec(test_w) @ wvec(donors).T, 1).cpu().numpy()

    def generate(style_sets, seed):
        out = {}
        for i in range(0, len(test_w), 32):
            for w, g in zip(test_w[i:i + 32], sdt_generate(sdt, style_sets[i:i + 32], content, TEST, args.temp,
                                                           seed=seed * 10000 + i)):
                out[w] = g
        return {(w, c): render(out[w][c]) for w in test_w for c in TEST}

    res = {"oracle_donor": None, "points": []}
    items_all = {}
    items = {}
    score_all({"oracle": {(w, c): glyph(G, donors[oracle[i]], c) for i, w in enumerate(test_w) for c in TEST}},
              test_w, G, scorer, dev, use_chamfer=False, items=items)
    res["oracle_donor"] = float(items[("oracle", "learned_writer")].mean())
    items_all["oracle"] = items[("oracle", "learned_writer")]
    print("oracle donor", res["oracle_donor"], flush=True)

    for k in args.ks:
        seeds = [0] if k == 41 else list(range(args.seeds))
        per = {}
        for sd in seeds:
            rng = np.random.default_rng(1000 * sd + k)
            own_idx = {w: rng.choice(non_test(C, w), k, replace=False) for w in test_w}
            own = {w: C["en"][w][own_idx[w]] for w in test_w}
            q = torch.stack([one(own[w]) for w in test_w])
            top = torch.argmax(q @ d_en.T, 1).cpu().numpy()
            nearest = {w: donors[top[i]] for i, w in enumerate(test_w)}
            cand = {"borrow": {(w, c): glyph(G, nearest[w], c) for w in test_w for c in TEST}}
            refs = {"sdt_own": [own[w] if k >= 15 else own[w][np.resize(np.arange(k), 15)] for w in test_w],
                    "sdt_donor": [donor_refs[nearest[w]] for w in test_w]}
            if k < 15:
                refs["sdt_mix"] = [np.concatenate([own[w], donor_refs[nearest[w]][:15 - k]]) for w in test_w]
            for name, st in refs.items():
                if name == "sdt_donor" and k not in args.donor_ks:
                    continue
                cand[name] = generate(st, sd)
            items = {}
            score_all(cand, test_w, G, scorer, dev, use_chamfer=False, items=items)
            for name in cand:
                per.setdefault(name, []).append(items[(name, "learned_writer")])
            print(f"k={k} seed {sd}: " + " ".join(f"{m} {np.mean(v[-1]):.3f}" for m, v in per.items()), flush=True)
        pt = {"k": k, "seeds": len(seeds)}
        for name, v in per.items():
            pw = np.mean(v, 0)
            items_all[(k, name)] = pw
            pt[name] = float(pw.mean())
        bs = np.random.default_rng(0)
        for a in [m for m in per if m != "borrow"] + ["oracle"]:
            d = (items_all[(k, a)] if a != "oracle" else items_all["oracle"]) - items_all[(k, "borrow")]
            bb = [d[bs.integers(0, len(d), len(d))].mean() for _ in range(5000)]
            pt[f"{a}_minus_borrow"] = {"diff": float(d.mean()),
                                       "ci95": [float(np.percentile(bb, 2.5)), float(np.percentile(bb, 97.5))]}
        res["points"].append(pt)
        print("==", json.dumps({a: (round(b, 3) if isinstance(b, float) else b) for a, b in pt.items()
                                if not isinstance(b, dict)}),
              {a: round(b["diff"], 3) for a, b in pt.items() if isinstance(b, dict)}, flush=True)
        json.dump(res, open(args.out, "w"), indent=1)
    print("wrote", args.out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--encoder", default="runs/bench/b1_style2_early.pt")
    ap.add_argument("--scorer", default="runs/bench/b1_scorer.pt")
    ap.add_argument("--sdt-en", default="data/sdt_en/checkpoint-iter91999.pth")
    ap.add_argument("--temp", type=float, default=0.45)
    ap.add_argument("--ks", type=int, nargs="+", default=[1, 3, 5, 10, 15, 40])
    ap.add_argument("--donor-ks", type=int, nargs="+", default=[5, 15])
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--out", default="runs/bench/b3_letters.json")
    args = ap.parse_args()
    run(args)


if __name__ == "__main__":
    main()
