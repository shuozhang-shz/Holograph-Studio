"""P5a check: is the PDF-only profile as good as the one built from the glyph sheet + homework?

For each Chinese test character the person really wrote, generate it with a profile's SDT
(its own style references, its fine-tuned decoder; 3 seeds) and measure
  dist   chamfer distance to the real sample (p1.prime_eval points, height-normalised)
  read   the independent recogniser (runs/b2/recog_eval.pt) reads the intended character top-1
Test sets: the glyph sheet's two held-out lines (written neatly, never used by either profile's
training) and characters from the homework files the PDF-only profile held out (written as
homework; the sheet profile's decoder did see these files). Reference rows: the base SDT
with each profile's style references, and with another (CASIA) person's references.

  python -m p3.auto_eval --names me_sheet me_auto      # -> runs/p5/auto_eval.json
"""
import argparse
import json
import os
import pickle

import numpy as np
import torch
import torch.nn.functional as F


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--names", nargs="+", default=["me_sheet", "me_auto"])
    ap.add_argument("--other", default="C010")
    ap.add_argument("--n-hw", type=int, default=150)
    a = ap.parse_args()
    from bench.b1_cross import SDT, render
    from bench.b2_consistency import reliable
    from bench.b2_pot import load_recog
    from p1.prime_eval import chamfer, points
    from p2.generate import ZH_CONTENT, load_sdt, run
    zh_content = pickle.load(open(ZH_CONTENT, "rb"))
    users = pickle.load(open("data/p3/users.pkl", "rb"))
    sheet_test = [(r["ch"], r["stroke_list"]) for r in users["me"]["held_rows"]
                  if r["kind"] == "cjk" and reliable(r) and r["ch"] in zh_content]
    auto_kit = pickle.load(open("data/p3/me_auto/kit.pkl", "rb"))
    hw = [(c, s) for c, v in auto_kit["held_chars"].items() if "一" <= c <= "鿿" and c in zh_content for s in v]
    rng = np.random.default_rng(0)
    hw = [hw[i] for i in rng.choice(len(hw), min(a.n_hw, len(hw)), replace=False)]
    rec, cls = load_recog("runs/b2/recog_eval.pt")
    base_ck = os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth")

    def evaluate(model, style, test):
        chars = sorted({c for c, _ in test})
        gens = {c: [] for c in chars}
        for seed in range(3):
            for i in range(0, len(chars), 64):
                for c, s in run(model, style, zh_content, chars[i:i + 64], 0.45, 120, seed=seed).items():
                    gens[c].append(s)
        d = []
        for c, real in test:
            pr = points(real)
            d.append(np.mean([chamfer(points(g), pr) for g in gens[c]]))
        flat = [(c, g) for c in chars for g in gens[c]]
        x = torch.tensor(np.stack([render(g) for _, g in flat]), device="cuda")
        with torch.no_grad():
            top = torch.cat([F.softmax(rec(x[i:i + 1024]).float(), 1).argmax(1) for i in range(0, len(x), 1024)]).cpu().numpy()
        ok = [cls.get(c, -1) == t for (c, _), t in zip(flat, top)]
        d = np.array(d)
        bs = [rng.choice(d, len(d)).mean() for _ in range(1000)]
        return {"dist": float(d.mean()), "dist_ci": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                "read": float(np.mean(ok)), "n": len(test), "per_item": d.tolist()}

    res = {}
    base = load_sdt("configs/CHINESE_CASIA.yml", base_ck)
    for name in a.names:
        kit = pickle.load(open(f"data/p3/{name}/kit.pkl", "rb"))
        ft = load_sdt("configs/CHINESE_CASIA.yml", base_ck)
        ft.load_state_dict(torch.load(f"data/p3/{name}/sdt_ft.pt", map_location="cuda"))
        for tname, test in (("sheet_held", sheet_test), ("homework_held", hw)):
            res[f"{name}/finetuned/{tname}"] = evaluate(ft, kit["zh_style"], test)
            res[f"{name}/base/{tname}"] = evaluate(base, kit["zh_style"], test)
            print(name, tname, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in res[f"{name}/finetuned/{tname}"].items() if k != "per_item"},
                  "base", round(res[f"{name}/base/{tname}"]["dist"], 4), flush=True)
        del ft
        torch.cuda.empty_cache()
    for tname, test in (("sheet_held", sheet_test), ("homework_held", hw)):
        res[f"other_{a.other}/base/{tname}"] = evaluate(base, users[a.other]["zh_style"], test)
        print("other", tname, round(res[f"other_{a.other}/base/{tname}"]["dist"], 4), flush=True)
    # paired difference auto - sheet (fine-tuned)
    for tname in ("sheet_held", "homework_held"):
        x = np.array(res[f"{a.names[1]}/finetuned/{tname}"]["per_item"]) - np.array(res[f"{a.names[0]}/finetuned/{tname}"]["per_item"])
        bs = [rng.choice(x, len(x)).mean() for _ in range(2000)]
        res[f"diff_{tname}"] = {"mean": float(x.mean()), "ci": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]}
        print("auto - sheet", tname, res[f"diff_{tname}"], flush=True)
    os.makedirs("runs/p5", exist_ok=True)
    json.dump(res, open("runs/p5/auto_eval.json", "w"), indent=1)


if __name__ == "__main__":
    main()
