"""P10: re-blend the Chinese of presets that lean on one source writer.

The writer-identification check (p10.writer_id) found some presets identified as one of their
three writers (the most distinctive hand pulls the SDT blend). For such a preset: draw K writers
from its candidates (same character, p10.select; none used by another preset), 15 style
references spread over them, generate the 63 check characters, and score with the writer-ID
model against the 720 real writers: stand-out = d(nearest) / d(second). Real identifications have
a median of 0.46 and 90% below 0.91; the first draw at >= TARGET is kept (else the best).
The preset's glyph library is then cleared (regenerate with p10.library).

  python -m p10.search --only cursive small big wide tall      # GPU:
"""
import argparse
import json
import os
import pickle

import numpy as np
import torch

TARGET, K, TRIALS = float(__import__("os").environ.get("FN_TARGET", 0.85)), 4, 14


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="+", required=True)
    a = ap.parse_args()
    from bench.b1_cross import SDT, render
    from bench.b1_style2 import SetEncoder
    from p2.generate import ZH_CONTENT, filter_variants, load_sdt, run
    from p10.build import _norm
    from p10.sample import CHARS
    dev = "cuda"
    src = pickle.load(open("data/p10/sources.pkl", "rb"))
    G = np.load("data/p10/writer_id_gallery.npz")
    A, gw = G["A"], [int(w) for w in G["writers"]]
    enc = SetEncoder().to(dev).eval()
    enc.load_state_dict(torch.load("data/p10/writer_id.pt", map_location=dev)["model"])
    m = load_sdt("configs/CHINESE_CASIA.yml", os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"))
    zh_content = pickle.load(open(ZH_CONTENT, "rb"))
    report = {}
    rc = None
    for name in a.only:
        rng = np.random.default_rng(sum(map(ord, name)) * 31)
        other = {w for n, g in src["groups"].items() if n != name for w in g}
        for n in src["groups"]:                           # writers already blended into other presets
            if n != name:
                kp = pickle.load(open(f"data/p3/preset_{n}/kit.pkl", "rb"))["preset"]
                other |= set(kp.get("zh_writers", []))
        other |= set(src["groups"][name])                 # and none of this preset's first three
        pool = [w for w in src["cands"][name] if w not in other]
        best = None
        # score drafts chosen the way the library will choose them (tidy presets: the surest only)
        tidy = pickle.load(open(f"data/p3/preset_{name}/kit.pkl", "rb"))["preset"].get("tidy", {})
        nvar, kp = (tidy.get("variants", 3), tidy.get("keep_p", 0.8)) if tidy else (3, 0.8)
        for t in range(TRIALS):
            ws = [int(x) for x in rng.choice(pool, K, replace=False)]
            refs = []
            for i, w in enumerate(ws):
                zh = src["writers"][w]["zh"]
                n = 15 // K + (1 if i < 15 % K else 0)
                refs += [zh[j] for j in rng.choice(len(zh), n, replace=False)]
            refs = [refs[i] for i in rng.permutation(len(refs))]
            style = np.stack([render(_norm(s), width=1) for _, s in refs]).astype(np.uint8)
            o = {"x": {"cjk": {c: [] for c in CHARS}, "en": {}}}
            for v in range(nvar):
                for c, s in run(m, style, zh_content, CHARS, tidy.get("temp", 0.45), 120, seed=v).items():
                    o["x"]["cjk"][c].append(s)
            if tidy.get("full_strokes"):                  # the neatest preset's own choice (p10.neatest)
                from bench.b2_pot import load_recog
                from p10.neatest import choose
                if rc is None:
                    rc = load_recog("runs/b2/recog.pt")
                o["x"]["cjk"] = choose(o["x"]["cjk"], *rc, keep_p=kp, keep=tidy.get("slant_keep", 1.0),
                                      square=tidy.get("square", 0.0))
            else:
                filter_variants(o, "runs/b2/recog.pt", keep_p=kp, min_keep=2, top1=True)
            imgs = [render(v[0]) for v in o["x"]["cjk"].values() if v]
            with torch.no_grad():
                x = torch.tensor(np.stack([np.stack([imgs[i] for i in rng.choice(len(imgs), 30, replace=False)])
                                           for _ in range(6)]), device=dev)
                P = enc(x, "zh").mean(0).cpu().numpy()
            P /= np.linalg.norm(P)
            d = 1 - A @ P
            o_ = np.argsort(d)
            ratio = float(d[o_[0]] / d[o_[1]])
            print(f"{name} trial {t}: writers {ws} -> nearest {gw[o_[0]]}, stand-out {ratio:.2f}", flush=True)
            if best is None or ratio > best[0]:
                best = (ratio, ws, style, refs, gw[o_[0]])
            if ratio >= TARGET:
                break
        ratio, ws, style, refs, near = best
        d = f"data/p3/preset_{name}"
        kit, gen = pickle.load(open(f"{d}/kit.pkl", "rb")), pickle.load(open(f"{d}/gen.pkl", "rb"))
        kit["zh_style"], kit["kit_zh"] = style, [(c, _norm(s)) for c, s in refs]
        kit["preset"]["zh_writers"] = ws
        gen["cjk"] = {}                                   # the library is regenerated with the new blend
        pickle.dump(kit, open(f"{d}/kit.pkl", "wb"))
        pickle.dump(gen, open(f"{d}/gen.pkl", "wb"))
        report[name] = {"zh_writers": ws, "standout": ratio, "nearest": near}
        print(f"{name}: kept writers {ws}, stand-out {ratio:.2f}", flush=True)
    json.dump(report, open("runs/p10/search.json", "w"), indent=1)


if __name__ == "__main__":
    main()
