"""P11 pass line, simulated: does a profile built from a collection sheet write like that person?

Writers: CASIA-OLHWDB writers of SDT's test split (SDT never saw them) that are in the P10
writer-identification gallery (p10.writer_id: 720 writers, 93% top-1 from 30 unseen characters of
the real person). For each writer the sheets are filled from their own writing (p11.simulate),
profiles are built (p11.build, no calibration: only the glyphs are judged), and the 63 check
characters (p10.sample.CHARS, never in the identification model's training) are generated the way
writing a page generates them (Profile.ensure). Their embedding is compared with the gallery:
  rank   of the true writer among the 720 (0 = identified)
  top-1  share of writers identified
Variants: short sheet fast, long sheet fast, long sheet quality (fine-tuned SDT).

  python -m p11.sim_eval --writers 6 13 ... --variants short_fast long_fast long_quality   # GPU:
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import torch

VARIANTS = {"short_fast": ("short_zh", "fast"), "long_fast": ("long_zh", "fast"), "long_quality": ("long_zh", "quality")}


def score(name, enc, A, gw, w, rng, dev="cuda"):
    from bench.b1_cross import render
    from p10.sample import CHARS
    from p3.write import Profile
    prof = Profile(name, use_calib=False)
    prof.ensure(set(CHARS))
    imgs = [render(prof.gen["cjk"][c][0]) for c in CHARS if prof.gen["cjk"].get(c)]
    with torch.no_grad():
        x = torch.tensor(np.stack([np.stack([imgs[i] for i in rng.choice(len(imgs), 30, replace=False)]) for _ in range(6)]),
                         device=dev)
        P = enc(x, "zh").mean(0).cpu().numpy()
    P /= np.linalg.norm(P)
    d = 1 - A @ P
    o = np.argsort(d)
    rank = int(np.where(np.array(gw)[o] == w)[0][0])
    return {"rank": rank, "nearest": int(gw[o[0]]), "ratio_true_vs_best_other": float(d[gw.index(w)] / d[o[0] if gw[o[0]] != w else o[1]])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--writers", nargs="+", type=int, required=True)
    ap.add_argument("--variants", nargs="+", default=list(VARIANTS))
    ap.add_argument("--out", default="runs/p11/sim_eval.json")
    a = ap.parse_args()
    from bench.b1_style2 import SetEncoder
    G = np.load("data/p10/writer_id_gallery.npz")
    A, gw = G["A"], [int(x) for x in G["writers"]]
    enc = SetEncoder().to("cuda").eval()
    enc.load_state_dict(torch.load("data/p10/writer_id.pt", map_location="cuda")["model"])
    res = json.load(open(a.out)) if os.path.exists(a.out) else {}
    for w in a.writers:
        for v in a.variants:
            key = f"{v}/{w}"
            if key in res:
                continue
            sheet, mode = VARIANTS[v]
            name = f"sim11_{v}_{w}"
            subprocess.run([sys.executable, "-m", "p11.build", "--export", f"data/p11/export/sim_{sheet}_{w}", "--name", name,
                            "--mode", mode, "--no-calib"], check=True)
            r = score(name, enc, A, gw, w, np.random.default_rng(w))
            res[key] = r
            print(f"{key}: rank {r['rank']}, nearest {r['nearest']}", flush=True)
            os.makedirs(os.path.dirname(a.out), exist_ok=True)
            json.dump(res, open(a.out, "w"), indent=1)
    summ = {}
    for v in a.variants:
        ranks = [res[f"{v}/{w}"]["rank"] for w in a.writers if f"{v}/{w}" in res]
        if ranks:
            summ[v] = {"n": len(ranks), "top1": float(np.mean([r == 0 for r in ranks])), "top5": float(np.mean([r < 5 for r in ranks])),
                       "median_rank": float(np.median(ranks))}
    res["_summary"] = summ
    json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps(summ, indent=1), flush=True)


if __name__ == "__main__":
    main()
