"""Generate Chinese glyphs as pen trajectories with SDT (CVPR'23).

Uses the SDT code and Chinese checkpoint (FN_SDT, read
only) and one CASIA writer's style samples. Unlike that workspace's build_bank.py,
which rendered PNGs, this keeps the strokes so every glyph on the page can be drawn
by the same pen model.

Output pickle: {char: [variant, ...]}, each variant a list of (N, 2) float arrays,
y pointing down.

  FN_SDT=<SDT code> python -m p1.sdt_traj --out data/p1/cjk_307.pkl
"""
import argparse
import os
import pickle
import sys

import numpy as np
import torch

SDT = os.environ.get("FN_SDT", "third_party/sdt")
sys.path.insert(0, SDT)
from parse_config import cfg, cfg_from_file, assert_and_infer_cfg  # noqa: E402
from models.model import SDT_Generator  # noqa: E402

from .content_a32 import characters  # noqa: E402


def to_strokes(pred):
    """SDT rows are (dx, dy, pen_down, stroke_end, char_end)."""
    xy = np.cumsum(pred[:, :2], 0)
    end = np.where(pred[:, 4] == 1)[0]
    n = end[0] if len(end) else len(pred)
    strokes, start = [], 0
    for i in range(n):
        if pred[i, 3] == 1:
            if i >= start:
                strokes.append(xy[start:i + 1])
            start = i + 1
    if start < n:
        strokes.append(xy[start:n])
    return [s.astype(np.float32) for s in strokes if len(s) >= 2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--style", default="307.pkl")
    ap.add_argument("--variants", type=int, default=6)
    ap.add_argument("--temp", type=float, default=0.62)
    ap.add_argument("--device", default="mps")
    args = ap.parse_args()

    content = pickle.load(open(os.path.join(WB, "extracted", "Chinese_content.pkl"), "rb"))
    chars = sorted(c for c in characters() if c in content)
    print(f"{len(chars)} Chinese characters: {''.join(chars)}")

    cfg_from_file(os.path.join(SDT, "configs/CHINESE_CASIA.yml"))
    assert_and_infer_cfg()
    dev = torch.device(args.device if args.device != "mps" or torch.backends.mps.is_available() else "cpu")
    model = SDT_Generator(num_encoder_layers=cfg.MODEL.ENCODER_LAYERS,
                          num_head_layers=cfg.MODEL.NUM_HEAD_LAYERS,
                          wri_dec_layers=cfg.MODEL.WRI_DEC_LAYERS,
                          gly_dec_layers=cfg.MODEL.GLY_DEC_LAYERS)
    model.load_state_dict(torch.load(os.path.join(SDT, "model_zoo_sdt/Chinese/checkpoint-iter199999.pth"),
                                     map_location="cpu", weights_only=False))
    model.to(dev).eval()

    style_list = pickle.load(open(os.path.join(WB, "extracted", args.style), "rb"))
    idx = np.random.default_rng(11).choice(len(style_list), 15, replace=False)
    style = np.stack([style_list[i]["img"] for i in idx]).astype(np.float32) / 255.0
    style_t = torch.tensor(style[:, None])

    bank = {c: [] for c in chars}
    torch.manual_seed(0)
    for v in range(args.variants):
        c_img = torch.tensor(np.stack([content[c] for c in chars])[:, None] / 255.0, dtype=torch.float32)
        s = style_t[None].repeat(len(chars), 1, 1, 1, 1).to(dev)
        with torch.no_grad():
            pred = model.inference(s, c_img.to(dev), 110, args.temp).cpu().numpy()
        for c, p in zip(chars, pred):
            bank[c].append(to_strokes(p))
        print(f"variant {v + 1}/{args.variants}", flush=True)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "wb") as f:
        pickle.dump({"style": args.style, "temp": args.temp, "glyphs": bank}, f)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
