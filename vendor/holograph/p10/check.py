"""P10 check, part 2 (GPU): is a preset anybody real?

Writer embedding: the B1 v6 set encoder (bench/b1_style2, trained so that sets of the same
person's characters embed close together). Every glyph is rendered the same way (bench.b1_cross
render) from strokes, real and generated alike.

  real writers (all OLHWDB1.x writers with enough characters): two disjoint random sets of K
    characters -> A_w, B_w;  own distance d_own(w) = 1 - cos(A_w, B_w)
  preset p: K of its characters -> P;  nearest real writer: min_w 1 - cos(P, A_w)
  pass: the nearest real writer is further than a typical writer is from himself
        (nearest > median d_own), and the preset's own source writers are not the nearest
  controls: SDT copies of one writer (p10.sample) should land near that writer -- they show the
    embedding can see who a generated hand imitates.
Same for letters/digits with the "en" head (sets of K_EN).

  python -m p10.check        # GPU -> runs/p10/check.json
"""
import argparse
import json
import pickle

import numpy as np
import torch

K, K_EN, DRAWS = 30, 20, 6


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default="runs/bench/b1_style2.pt")
    ap.add_argument("--glyphs", default="data/p10/preset_glyphs.pkl")
    a = ap.parse_args()
    from bench.b1_cross import render
    from bench.b1_style2 import SetEncoder
    dev = "cuda"
    ck = torch.load(a.ckpt, map_location=dev, weights_only=False)
    enc = SetEncoder().to(dev).eval()
    enc.load_state_dict(ck["model"])
    rng = np.random.default_rng(0)

    @torch.no_grad()
    def embed(sets, script):
        x = torch.tensor(np.stack([np.stack([render(s) for s in st]) for st in sets]), device=dev)
        return torch.cat([enc(x[i:i + 64], script) for i in range(0, len(x), 64)]).cpu().numpy()

    D = pickle.load(open("data/casia_pot/chars.pkl", "rb"))["chars"]
    zh_sets_a, zh_sets_b, en_a, en_b, ws = [], [], [], [], []
    for w, v in D.items():
        zh = [s for c, s in v if "一" <= c <= "鿿" and s]
        al = [s for c, s in v if c.isascii() and c.isalnum() and s]
        if len(zh) < 2 * K or len(al) < 2 * K_EN:
            continue
        i = rng.permutation(len(zh))
        j = rng.permutation(len(al))
        zh_sets_a.append([zh[t] for t in i[:K]])
        zh_sets_b.append([zh[t] for t in i[K:2 * K]])
        en_a.append([al[t] for t in j[:K_EN]])
        en_b.append([al[t] for t in j[K_EN:2 * K_EN]])
        ws.append(w)
    del D
    A, B = embed(zh_sets_a, "zh"), embed(zh_sets_b, "zh")
    EA, EB = embed(en_a, "en"), embed(en_b, "en")
    own_zh = 1 - (A * B).sum(1)
    own_en = 1 - (EA * EB).sum(1)
    other_zh = 1 - (A @ A.T)[np.triu_indices(len(A), 1)]
    print(f"{len(ws)} real writers; own distance zh median {np.median(own_zh):.3f}, other writers median "
          f"{np.median(other_zh):.3f}", flush=True)
    # how clearly one real person stands out: for a real writer's second half B_w, the distance to
    # its own first half over the distance to the nearest OTHER writer (< 1: identified)
    def standout(E1, E2):
        S = 1 - E2 @ E1.T
        selfd = np.diag(S).copy()
        np.fill_diagonal(S, np.inf)
        return selfd / S.min(1)
    so_zh, so_en = standout(A, B), standout(EA, EB)
    print(f"real halves: zh top-1 identified {(so_zh < 1).mean():.3f}, stand-out ratio median {np.median(so_zh):.2f}; "
          f"en top-1 {(so_en < 1).mean():.3f}, median {np.median(so_en):.2f}", flush=True)
    G = pickle.load(open(a.glyphs, "rb"))
    res = {"n_writers": len(ws), "own_zh_median": float(np.median(own_zh)), "own_zh_p10": float(np.percentile(own_zh, 10)),
           "other_zh_median": float(np.median(other_zh)), "own_en_median": float(np.median(own_en)), "presets": {}}
    widx = {w: i for i, w in enumerate(ws)}
    for name, g in G.items():
        r = {}
        for script, pool, k, E, own in (("zh", [s for _, s in g["zh"]], K, A, own_zh), ("en", [s for _, s in g["en"]], K_EN, EA, own_en)):
            if len(pool) < k:
                continue
            sets = [[pool[t] for t in rng.choice(len(pool), k, replace=False)] for _ in range(DRAWS)]
            P = embed(sets, script).mean(0)
            P /= np.linalg.norm(P)
            d = 1 - E @ P
            o = np.argsort(d)
            src = [widx[w] for w in g["writers"] if w in widx]
            src = [widx[w] for w in g["writers"] if w in widx]
            ratio = float(d[o[0]] / d[o[1]])          # nearest over second nearest
            so = so_zh if script == "zh" else so_en
            # per writer: is the preset as close to w as w's own other half is?  ("this is w")
            hit = np.where(d <= own)[0]
            r[script] = {"nearest": float(d[o[0]]), "nearest_writer": int(ws[o[0]]),
                         "n_writers_matched": int(len(hit)), "matched": [int(ws[i]) for i in hit[np.argsort(d[hit])][:10]],
                         "matched_sources": [int(ws[i]) for i in hit if i in src],
                         "margin": float(np.min(d / own)),
                         "standout": ratio, "standout_pct_of_real": float((so < ratio).mean()),
                         "nearest_vs_own_median": float(d[o[0]] / np.median(own)),
                         "share_of_own_below": float((own < d[o[0]]).mean()),
                         "source_ranks": [int(np.where(o == s)[0][0]) for s in src],
                         "source_dist": [float(d[s]) for s in src]}
        res["presets"][name] = r
        z = r.get("zh", {})
        print(f"{name:14s} stand-out zh {z.get('standout', float('nan')):.2f} (real writers below: "
              f"{100 * z.get('standout_pct_of_real', float('nan')):.0f}%)" +
              (f", en {r['en']['standout']:.2f} ({100 * r['en']['standout_pct_of_real']:.0f}%)" if 'en' in r else "") + " |", end=" ")
        print(f"zh: matches {z.get('n_writers_matched')} writer(s) {z.get('matched', [])[:5]}, "
              f"min d/own {z.get('margin', float('nan')):.2f}, source ranks {z.get('source_ranks')}" +
              (f" | en: matches {r['en']['n_writers_matched']} {r['en']['matched'][:5]}, min d/own {r['en']['margin']:.2f}, "
               f"source ranks {r['en']['source_ranks']}" if "en" in r else ""), flush=True)
    json.dump(res, open("runs/p10/check.json", "w"), indent=1)


if __name__ == "__main__":
    main()
