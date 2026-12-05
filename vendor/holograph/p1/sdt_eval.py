"""Does SDT, given a writer's Chinese characters as style, write unseen characters the
way that writer does? Writer-identification test on real CASIA-OLHWDB writers.

For each of 16 writers, 40 test characters are held out of the 15 style references.
SDT writes each test character in that writer's style; among the 16 writers' REAL
images of the character, the writer's own one is ranked by distance to the generated
one (0 = nearest, 1 = farthest, random 0.5). Control: the same character generated in
another writer's style. Distance: symmetric chamfer between ink pixels after fitting
each character to its own box (so placement and size do not matter, shape does).

  python -m p1.sdt_eval
"""
import argparse
import glob
import json
import os
import pickle
import random
import sys

import numpy as np
import torch

SDT = os.environ.get("FN_SDT", "third_party/sdt")     # SDT code and checkpoint, used read-only


def ink_points(img, n=200, rng=None):
    """Ink pixels of a white-background image, centred and scaled by the larger side."""
    ys, xs = np.nonzero(np.asarray(img) < 128)
    if len(xs) == 0:
        return np.zeros((1, 2))
    p = np.stack([xs, ys], 1).astype(np.float64)
    lo, hi = p.min(0), p.max(0)
    p = (p - (lo + hi) / 2) / max((hi - lo).max(), 1.0)
    if len(p) > n:
        p = p[(rng or np.random.default_rng(0)).choice(len(p), n, replace=False)]
    return p


def chamfer(a, b):
    d = np.linalg.norm(a[:, None] - b[None], axis=2)
    return d.min(1).mean() + d.min(0).mean()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--style-dir", default="data/casia_zh/style")
    ap.add_argument("--content", default="data/casia_zh/Chinese_content.pkl")
    ap.add_argument("--chars", type=int, default=40)
    ap.add_argument("--temp", type=float, default=0.45)
    ap.add_argument("--out", default="runs/p1/sdt_eval.json")
    ap.add_argument("--figure", default="runs/p1/sdt_eval_307.png", help="side-by-side sheet for --figure-writer")
    ap.add_argument("--figure-writer", default="307")
    ap.add_argument("--figure-other", default="341")
    args = ap.parse_args()

    sys.path.insert(0, SDT)
    from parse_config import cfg, cfg_from_file, assert_and_infer_cfg
    from models.model import SDT_Generator
    from utils.util import coords_render
    cfg_from_file(os.path.join(SDT, "configs/CHINESE_CASIA.yml"))
    assert_and_infer_cfg()
    model = SDT_Generator(num_encoder_layers=cfg.MODEL.ENCODER_LAYERS, num_head_layers=cfg.MODEL.NUM_HEAD_LAYERS,
                          wri_dec_layers=cfg.MODEL.WRI_DEC_LAYERS, gly_dec_layers=cfg.MODEL.GLY_DEC_LAYERS)
    model.load_state_dict(torch.load(os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"),
                                     map_location="cpu", weights_only=False))
    model.cuda().eval()
    content = pickle.load(open(args.content, "rb"))

    writers = {}
    for path in sorted(glob.glob(os.path.join(args.style_dir, "*.pkl"))):
        rows = pickle.load(open(path, "rb"))
        writers[os.path.basename(path)[:-4]] = {r["label"]: r["img"] for r in rows}
    ids = sorted(writers)
    common = sorted(set.intersection(*[set(v) for v in writers.values()]) & set(content))
    rng = random.Random(0)
    test = rng.sample(common, args.chars)
    print(f"{len(ids)} writers, {len(common)} characters in common, testing {len(test)}")

    def style_of(w):
        pool = [c for c in writers[w] if c not in test]
        pick = random.Random(w).sample(pool, 15)
        return torch.tensor(np.stack([writers[w][c] for c in pick])[:, None] / 255.0, dtype=torch.float32)

    def generate(w):
        s = style_of(w)[None].repeat(len(test), 1, 1, 1, 1).cuda()
        c = torch.tensor(np.stack([content[ch] for ch in test])[:, None] / 255.0, dtype=torch.float32).cuda()
        torch.manual_seed(0)
        with torch.no_grad():
            pred = model.inference(s, c, 120, args.temp).cpu().numpy()
        sos = np.zeros((len(test), 1, 5), np.float32)
        sos[:, 0, 2] = 1
        pred = np.concatenate([sos, pred], 1)
        return [np.asarray(coords_render(p.copy(), True, 64, 64, 2, 4)) for p in pred]

    gen = {w: generate(w) for w in ids}
    if args.figure and args.figure_writer in gen:
        from PIL import Image, ImageDraw, ImageFont
        a, b, k = args.figure_writer, args.figure_other, 10
        rows = [(f"writer {a}, real", [writers[a][ch] for ch in test[:k]]),
                (f"SDT in {a}'s style", gen[a][:k]),
                (f"SDT in {b}'s style", gen[b][:k]),
                (f"writer {b}, real", [writers[b][ch] for ch in test[:k]])]
        cell, lab = 96, 150
        sheet = Image.new("L", (lab + cell * k, cell * len(rows)), 255)
        d = ImageDraw.Draw(sheet)
        for r, (name, imgs) in enumerate(rows):
            d.text((6, r * cell + cell // 2 - 6), name, fill=90, font=ImageFont.load_default())
            for j, im in enumerate(imgs):
                sheet.paste(Image.fromarray(np.asarray(im, np.uint8)).resize((cell - 8, cell - 8)), (lab + j * cell + 4, r * cell + 4))
        sheet.save(args.figure)
        print("wrote", args.figure)
    real = {w: [ink_points(writers[w][ch]) for ch in test] for w in ids}
    own, other, top1 = [], [], []
    rng2 = random.Random(1)
    for w in ids:
        for k in range(len(test)):
            for gw, bucket in ((w, own), (rng2.choice([v for v in ids if v != w]), other)):
                q = ink_points(gen[gw][k])
                d = {v: chamfer(q, real[v][k]) for v in ids}
                order = sorted(ids, key=d.get)
                bucket.append(order.index(w) / (len(ids) - 1))
                if gw == w:
                    top1.append(order[0] == w)
    boot = np.random.default_rng(0)
    diff = np.array(own) - np.array(other)
    bs = [diff[boot.integers(0, len(diff), len(diff))].mean() for _ in range(5000)]
    res = {"writers": ids, "chars": test, "n": len(own),
           "own_style": {"mean_rank": float(np.mean(own)), "top1_writer_id": float(np.mean(top1)),
                         "share_top_quarter": float(np.mean(np.array(own) <= 0.25))},
           "other_style": {"mean_rank": float(np.mean(other)), "share_top_quarter": float(np.mean(np.array(other) <= 0.25))},
           "own_minus_other": {"mean": float(diff.mean()), "ci95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]},
           "chance_top1": 1 / len(ids)}
    per = {w: float(np.mean(own[i * len(test):(i + 1) * len(test)])) for i, w in enumerate(ids)}
    res["own_rank_per_writer"] = per
    print(json.dumps({k: v for k, v in res.items() if k not in ("chars",)}, indent=1, ensure_ascii=False))
    json.dump(res, open(args.out, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
