"""P10 check, part 4 (GPU): page-level checks of the presets (p10.pages glyphs).

  same person   the B2 text-line discriminator (runs/b2/disc_text.pt, as in p2.eval): cosine between
                a page's Chinese set (20) and digit set (10), mean of 8 draws. Reference: the 60
                simulated users' real held-out pages (data/p2/users.pkl) and mismatched pairs.
                AUC(real vs presets): 0.5 = as consistent as real people.
  legibility    the independent recogniser (runs/b2/recog_eval.pt): Chinese top-1, digits/letters
                intended class p >= 0.05 (as p2.eval), on the presets' written glyphs and on real
                writers' isolated characters of the same classes (OLHWDB1.x, 150 writers).

  python -m p10.page_check      # -> runs/p10/page_check.json
"""
import json
import pickle

import numpy as np
import torch
import torch.nn.functional as F


def main():
    from bench.b1_cross import render
    from bench.b1_style2 import SetEncoder
    from bench.b2_disc import auc
    from bench.b2_pot import load_recog
    from p2.eval import fixed_set
    dev = "cuda"
    enc = SetEncoder().to(dev)
    enc.load_state_dict(torch.load("runs/b2/disc_text.pt", map_location=dev, weights_only=False)["model"])
    enc.eval()
    reps = 8
    rng = np.random.default_rng(0)

    @torch.no_grad()
    def emb(sets, script):
        return enc(torch.tensor(np.stack(sets), device=dev), script).float()

    users = pickle.load(open("data/p2/users.pkl", "rb"))
    ws = sorted(users)
    real, mism = [], []
    ok = [w for w in ws if len(users[w]["held_digits"]) >= 5 and len(users[w]["held_zh"]) >= 40]
    for w in ok:
        hz = users[w]["held_zh"]
        ez = emb([fixed_set(hz, hz, 20, rng) for _ in range(reps)], "zh")
        ed = emb([fixed_set([s for _, s in users[w]["held_digits"]], hz, 10, rng) for _ in range(reps)], "en")
        real.append(float((ez * ed).sum(1).mean()))
        o = ok[(ok.index(w) + 1 + rng.integers(0, len(ok) - 1)) % len(ok)]
        do = emb([fixed_set([s for _, s in users[o]["held_digits"]], users[o]["held_zh"], 10, rng) for _ in range(reps)], "en")
        mism.append(float((ez * do).sum(1).mean()))
    P = pickle.load(open("data/p10/preset_pages.pkl", "rb"))
    pres = {}
    for name, gl in P.items():
        zh = [g["strokes"] for g in gl if g["kind"] == "cjk"]
        dg = [g["strokes"] for g in gl if g["kind"] == "digit"]
        ez = emb([fixed_set(zh, zh, 20, rng) for _ in range(reps)], "zh")
        ed = emb([fixed_set(dg, zh, 10, rng) for _ in range(reps)], "en")
        pres[name] = float((ez * ed).sum(1).mean())
    pv = np.array(list(pres.values()))
    res = {"same_person": {"real_mean": float(np.mean(real)), "mismatch_mean": float(np.mean(mism)),
                           "presets": pres, "auc_real_vs_presets": auc(np.array(real), pv),
                           "auc_real_vs_mismatch": auc(np.array(real), np.array(mism)),
                           "preset_percentile_in_real": {k: float((np.array(real) < v).mean()) for k, v in pres.items()}}}
    print(f"same person: real {np.mean(real):.3f}, mismatched {np.mean(mism):.3f}, presets {pv.mean():.3f}; "
          f"AUC real vs presets {res['same_person']['auc_real_vs_presets']:.3f} "
          f"(real vs mismatched {res['same_person']['auc_real_vs_mismatch']:.3f})", flush=True)
    # legibility
    rm, rc = load_recog("runs/b2/recog_eval.pt", dev)

    @torch.no_grad()
    def read(items):
        imgs = np.stack([render(s) for _, s, _ in items])
        lp = torch.cat([F.log_softmax(rm(torch.tensor(imgs[a:a + 2048], device=dev)).float(), 1)
                        for a in range(0, len(imgs), 2048)]).cpu().numpy()
        acc = {"cjk": [], "digit": [], "latin": []}
        for i, (c, _, k) in enumerate(items):
            y = rc[c]
            acc[k].append(lp[i].argmax() == y if k == "cjk" else lp[i, y] >= np.log(0.05))
        return {k: float(np.mean(v)) for k, v in acc.items() if v}
    leg = {}
    classes = set()
    for name, gl in P.items():
        items = [(g["ch"], g["strokes"], g["kind"]) for g in gl if g["kind"] in ("cjk", "digit", "latin") and g["ch"] in rc]
        classes |= {c for c, _, _ in items}
        leg[name] = read(items)
    D = pickle.load(open("data/casia_pot/chars.pkl", "rb"))["chars"]
    wsr = rng.choice(sorted(D), 150, replace=False)
    items = []
    for w in wsr:
        for c, s in D[w]:
            if c in classes and s:
                k = "digit" if c.isdigit() and c.isascii() else "latin" if c.isascii() and c.isalpha() else "cjk"
                items.append((c, s, k))
    leg["real_writers"] = read(items)
    res["legibility"] = leg
    for k, v in leg.items():
        print(f"legibility {k:12s} " + " ".join(f"{a}={b:.3f}" for a, b in v.items()), flush=True)
    json.dump(res, open("runs/p10/page_check.json", "w"), indent=1)


if __name__ == "__main__":
    main()
