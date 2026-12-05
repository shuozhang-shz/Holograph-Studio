"""P11: how many Chinese characters must a person write before the generated ones look like them?

The user's own harvested homework characters (data/p3/me_auto/chars.pkl) stand in for sheets of
k characters: k distinct confident characters from the training files (15 of them are the SDT
style references), SDT Chinese fine-tuned on those k (k = 0: base model, the fast mode).
Characters the user wrote in the held-out homework files are generated and compared with the
user's real ones:
  id     the P10 writer-identification model, its 720 CASIA writers plus the user (gallery from 60
         real held-out characters): rank of the user for a probe of 30 generated characters
         (0 = identified), and d(user) / d(nearest other)
  real   the same for 30 real held-out characters not in the gallery (the ceiling)

  python -m p11.curve --ks 0 15 30 60 120 240      # GPU: -> runs/p11/curve.json
"""
import argparse
import json
import os
import pickle

import numpy as np
import torch

from p3.auto import Paths, held_file, is_cjk


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="me_auto")
    ap.add_argument("--ks", nargs="+", type=int, default=[0, 15, 30, 60, 120, 240, 480])
    ap.add_argument("--steps", type=int, default=1500)
    ap.add_argument("--out", default="runs/p11/curve.json")
    a = ap.parse_args()
    from bench.b1_cross import SDT, render
    from bench.b1_style2 import SetEncoder
    from p2.generate import ZH_CONTENT, filter_variants, load_sdt, run
    from p11.build import finetune
    dev = "cuda"
    rng = np.random.default_rng(0)
    P = Paths(a.name)
    chars = pickle.load(open(P.chars, "rb"))
    files = sorted({g["file"] for v in chars.values() for g in v})
    zh_content = pickle.load(open(ZH_CONTENT, "rb"))
    conf = lambda g: min(g["p"], g.get("p2", g["p"]))
    T = 0.7          # a homework has few characters both recognisers are sure of (966 at 0.7, 705 at 0.8)
    train = [(c, g["strokes"]) for c, v in chars.items() if is_cjk(c) and c in zh_content
             for g in v if not held_file(g["file"], files) and conf(g) >= T]
    held = {c: [g["strokes"] for g in v if held_file(g["file"], files) and conf(g) >= T]
            for c, v in chars.items() if is_cjk(c) and c in zh_content}
    held = {c: v for c, v in held.items() if v}
    hc = sorted(held)
    rng.shuffle(hc)
    gal_c, test_c = hc[:50], hc[50:]                  # held characters: the user's gallery / generated and compared
    print(f"train samples {len(train)}, held characters {len(held)}; gallery {len(gal_c)}, test {len(test_c)}", flush=True)
    # writer-ID gallery: 720 CASIA writers + the user (60 real held characters)
    G = np.load("data/p10/writer_id_gallery.npz")
    A = G["A"]
    enc = SetEncoder().to(dev).eval()
    enc.load_state_dict(torch.load("data/p10/writer_id.pt", map_location=dev)["model"])

    def emb(imgs, n=6):
        with torch.no_grad():
            x = torch.tensor(np.stack([np.stack([imgs[i] for i in rng.choice(len(imgs), min(30, len(imgs)), replace=False)])
                                       for _ in range(n)]), device=dev)
            e = enc(x, "zh").mean(0).cpu().numpy()
        return e / np.linalg.norm(e)
    with torch.no_grad():
        u = enc(torch.tensor(np.stack([render(held[c][0]) for c in gal_c])[None], device=dev), "zh")[0].cpu().numpy()
    u /= np.linalg.norm(u)
    A2 = np.vstack([A, u[None]])

    def score(imgs):
        d = 1 - A2 @ emb(imgs)
        o = np.argsort(d)
        rank = int(np.where(o == len(A2) - 1)[0][0])
        other = d[o[0]] if o[0] != len(A2) - 1 else d[o[1]]
        return {"rank": rank, "ratio": float(d[-1] / other)}
    res = json.load(open(a.out)) if os.path.exists(a.out) else {}
    res["real"] = score([render(held[c][-1]) for c in test_c])
    print("real:", res["real"], flush=True)
    rng2 = np.random.default_rng(1)
    pick_all = [train[i] for i in rng2.permutation(len(train))]
    base = load_sdt("configs/CHINESE_CASIA.yml", os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"))
    for k in a.ks:
        key = f"k{k}"
        if key in res:
            continue
        kk = max(k, 15)
        sheet = pick_all[:kk]
        style = np.stack([render(s, width=1) for _, s in sheet[:15]]).astype(np.uint8)
        name = f"curve_{k}"
        Pk = Paths(name)
        pickle.dump({"zh_style": style}, open(Pk.kit, "wb"))
        m = base
        if k > 0:
            finetune(Pk, sheet, [(c, held[c][0]) for c in gal_c[:40]], steps=a.steps)
            m = load_sdt("configs/CHINESE_CASIA.yml", os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"))
            m.load_state_dict(torch.load(Pk.sdt, map_location=dev))
        o = {"x": {"cjk": {c: [] for c in test_c}, "en": {}}}
        for v in range(6):
            for c, s in run(m, style, zh_content, test_c, 0.45, 120, seed=v).items():
                o["x"]["cjk"][c].append(s)
        filter_variants(o, "runs/b2/recog.pt", keep_p=0.8, min_keep=2, top1=True)
        imgs = [render(v[0]) for v in o["x"]["cjk"].values() if v]
        res[key] = score(imgs)
        pickle.dump(o["x"]["cjk"], open(os.path.join(Pk.d, "test_glyphs.pkl"), "wb"))
        if m is not base:
            del m
            torch.cuda.empty_cache()
        print(key, res[key], flush=True)
        json.dump(res, open(a.out, "w"), indent=1)
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
