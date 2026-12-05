"""P10 check, part 1 (GPU): glyphs to test whether a preset looks like a real person.

For every preset: its Chinese characters for a fixed list of 60 common characters (generated on
demand, the same filtering the page writer uses), and its letters/digits pool.
Controls -- SDT copies: the same 60 characters generated from ONE source writer's 15 references
(no blend). The embedding must put a copy near its writer, else the check below proves nothing.

  python -m p10.sample      # -> data/p10/preset_glyphs.pkl (for p10.check)
"""
import os
import pickle

import numpy as np

CHARS = list("的一是在不了有和人这中大为上个国我以要他时来用们生到作地于出就分对成会可主发年动同工也能下过子说产种面而方后多定行学法所民得经")


def main():
    import torch
    from bench.b1_cross import render
    from p2.generate import ZH_CONTENT, filter_variants, load_sdt, run
    from bench.b1_cross import SDT
    from p3.write import Profile
    from p10.build import _norm
    src = pickle.load(open("data/p10/sources.pkl", "rb"))
    out = {}
    for name in src["groups"]:
        prof = Profile(f"preset_{name}", use_calib=False)
        prof.ensure(set(CHARS))
        zh = [(c, prof.gen["cjk"][c][0]) for c in CHARS if prof.gen["cjk"].get(c)]
        en = [(c, v[0]) for c, v in prof.gen["own_warp"].items() if v]
        out[name] = {"zh": zh, "en": en, "writers": src["groups"][name]}
        print(name, len(zh), "Chinese,", len(en), "letters/digits", flush=True)
    # controls: copies of single source writers
    zh_content = pickle.load(open(ZH_CONTENT, "rb"))
    m = load_sdt("configs/CHINESE_CASIA.yml", os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"))
    rng = np.random.default_rng(1)
    for name in list(src["groups"])[:4]:
        w = src["groups"][name][0]
        wr = src["writers"][w]
        idx = rng.choice(len(wr["zh"]), 15, replace=False)
        style = np.stack([render(_norm(wr["zh"][i][1]), width=1) for i in idx]).astype(np.uint8)
        o = {"x": {"cjk": {c: [] for c in CHARS}, "en": {}}}
        for v in range(4):
            for c, s in run(m, style, zh_content, CHARS, 0.45, 120, seed=v).items():
                o["x"]["cjk"][c].append(s)
        filter_variants(o, "runs/b2/recog.pt", keep_p=0.8, min_keep=2, top1=True)
        out[f"copy_{w}"] = {"zh": [(c, v[0]) for c, v in o["x"]["cjk"].items() if v], "en": [], "writers": [w]}
        print("copy of", w, flush=True)
    del m
    torch.cuda.empty_cache()
    pickle.dump(out, open("data/p10/preset_glyphs.pkl", "wb"))


if __name__ == "__main__":
    main()
