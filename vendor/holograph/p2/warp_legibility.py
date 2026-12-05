"""P2: digit legibility against warp amplitude, with the real-handwriting baseline.

For the 60 users: every kit digit warped --reps times at each amplitude ("guarded": a warp is
redrawn, up to 5 times, until the filtering recogniser still reads it as its class with p >= 0.1),
plus the users' real held-out digits. Read by the independent recogniser (other writers, ResNet):
the intended class gets p >= 0.05, as in p2.eval. Same-class variation (chamfer between two warps
of the same kit glyph) is reported alongside.

  python -m p2.warp_legibility      # -> runs/p2/warp_legibility.json
"""
import argparse
import json
import pickle

import numpy as np
import torch
import torch.nn.functional as F

from bench.b1_cross import render
from bench.b2_pot import load_recog
from p2.page import warp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=4)
    ap.add_argument("--out", default="runs/p2/warp_legibility.json")
    args = ap.parse_args()
    from p1.prime_eval import chamfer, points
    users = pickle.load(open("data/p2/users.pkl", "rb"))
    rec_f, cls_f = load_recog("runs/b2/recog.pt")
    rec_e, cls_e = load_recog("runs/b2/recog_eval.pt")
    rng = np.random.default_rng(0)

    @torch.no_grad()
    def prob(rec, cls, glyphs, labels):
        x = torch.tensor(np.stack([render(g) for g in glyphs]), device="cuda")
        p = torch.cat([F.softmax(rec(x[a:a + 2048]).float(), 1) for a in range(0, len(x), 2048)])
        return p[torch.arange(len(labels)), torch.tensor([cls[c] for c in labels], device="cuda")].cpu().numpy()

    kit = [(c, [np.asarray(s, np.float64) for s in st]) for w in sorted(users) for c, st in users[w]["kit_digits"]]
    held = [(c, [np.asarray(s, np.float64) for s in st]) for w in sorted(users) for c, st in users[w]["held_digits"]]
    out = {}
    p = prob(rec_e, cls_e, [s for _, s in held], [c for c, _ in held])
    out["real_held"] = {"n": len(held), "legible": float((p >= 0.05).mean())}
    p = prob(rec_e, cls_e, [s for _, s in kit], [c for c, _ in kit])
    out["kit_unwarped"] = {"n": len(kit), "legible": float((p >= 0.05).mean())}
    print(out, flush=True)
    for amp in (0.02, 0.03, 0.04, 0.06):
        for guarded in (False, True):
            glyphs, labels, var = [], [], []
            for c, s in kit:
                ws = []
                for _ in range(args.reps):
                    for t in range(5 if guarded else 1):
                        g = warp(s, rng, amp)
                        if not guarded or prob(rec_f, cls_f, [g], [c])[0] >= 0.1:
                            break
                    ws.append(g)
                glyphs += ws
                labels += [c] * len(ws)
                var.append(chamfer(points(ws[0], 64), points(ws[1], 64)))
            p = prob(rec_e, cls_e, glyphs, labels)
            key = f"warp{amp:.2f}" + ("_guarded" if guarded else "")
            out[key] = {"legible": float((p >= 0.05).mean()), "pair_dist": float(np.mean(var))}
            print(key, out[key], flush=True)
    json.dump(out, open(args.out, "w"), indent=1)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
