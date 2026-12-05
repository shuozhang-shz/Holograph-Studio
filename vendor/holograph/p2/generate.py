"""P2 glyph generation for each simulated user (GPU).

  Chinese: SDT Chinese model, style = the user's 15 isolated Chinese characters.
  Letters and digits: SDT English model, style = the user's own kit digits (rendered like SDT's
           English style images: 64 px, 1 px strokes), repeated to 15 if fewer.

Each character is generated --variants times; the character recogniser (bench.b2_pot) then keeps
the variants it reads as that character (p >= --keep-p), at least the best --min-keep, so SDT
artefacts (stray dots, malformed glyphs) do not reach the page.

Output data/p2/gen.pkl: {user: {"cjk": {ch: [strokes, ...]}, "en": {ch: [strokes, ...]}}}, y down.

  python -m p2.generate
"""
import argparse
import os
import pickle
import sys

import numpy as np
import torch

from bench.b1_cross import EN, SDT, render, sdt_strokes
from p1.content_a32 import characters
from p1.paths import sdt_data

ZH_CONTENT = sdt_data("CASIA_CHINESE") + "/Chinese_content.pkl"   # p1.paths: data/sdt/CASIA_CHINESE or the SDT archive layout
USERS = "data/p2/users.pkl"
OUT = "data/p2/gen.pkl"


def load_sdt(cfg_file, ckpt):
    sys.path.insert(0, SDT)
    from parse_config import cfg, cfg_from_file, assert_and_infer_cfg
    from models.model import SDT_Generator
    cfg_from_file(os.path.join(SDT, cfg_file))
    assert_and_infer_cfg()
    m = SDT_Generator(num_encoder_layers=cfg.MODEL.ENCODER_LAYERS, num_head_layers=cfg.MODEL.NUM_HEAD_LAYERS,
                      wri_dec_layers=cfg.MODEL.WRI_DEC_LAYERS, gly_dec_layers=cfg.MODEL.GLY_DEC_LAYERS)
    m.load_state_dict(torch.load(ckpt, map_location="cpu", weights_only=False))
    return m.cuda().eval()


@torch.no_grad()
def run(model, style, content, chars, temp, max_len, seed):
    """style (15, 64, 64) uint8 -> {char: strokes}"""
    s = torch.tensor(style[None, :, None] / 255.0, dtype=torch.float32).cuda().repeat(len(chars), 1, 1, 1, 1)
    c = torch.tensor(np.stack([content[ch] for ch in chars])[:, None] / 255.0, dtype=torch.float32).cuda()
    torch.manual_seed(seed)
    pred = model.inference(s, c, max_len, temp).cpu().numpy()
    return {ch: sdt_strokes(p) for ch, p in zip(chars, pred)}


def filter_variants(out, recog, keep_p=0.1, min_keep=2, top1=False):
    """Keep the variants the recogniser reads as the intended character (p >= keep_p), at least
    the best min_keep, so SDT artefacts do not reach the page. In place on {user: {part: {ch: [...]}}}."""
    from bench.b2_pot import Recog
    ck = torch.load(recog, map_location="cuda", weights_only=False)
    cls = {c: i for i, c in enumerate(ck["classes"])}
    rec = Recog(len(cls)).cuda()
    rec.load_state_dict(ck["model"])
    rec.eval()
    kept = tot = 0
    for w in out:
        for part in ("cjk", "en"):
            for ch, vs in out[w][part].items():
                if ch not in cls or not vs:
                    continue
                imgs = torch.tensor(np.stack([render(v) if v else np.full((64, 64), 255, np.uint8) for v in vs])).cuda()
                with torch.no_grad():
                    P = torch.softmax(rec(imgs).float(), 1)
                    p = P[:, cls[ch]].cpu().numpy()
                    is_top = (P.argmax(1) == cls[ch]).cpu().numpy()
                order = np.argsort(-p)
                keep = [i for i in order if p[i] >= keep_p and vs[i] and (is_top[i] or not top1)]
                if len(keep) < min_keep:
                    keep = [i for i in order if vs[i]][:min_keep]
                out[w][part][ch] = [vs[i] for i in keep]
                kept += len(keep)
                tot += len(vs)
    print(f"kept {kept}/{tot} variants after the recogniser check", flush=True)


def warp_pool(users, recog, amp=0.06, n=24, tries=8, keep_p=0.5, seed=0):
    """For every kit digit, n smooth warps (p2.page.warp, amplitude amp), each redrawn up to
    tries times until the filtering recogniser still reads it as its class with p >= keep_p.
    Unguarded, amplitude 0.06 drops digit legibility (independent recogniser) from 95% to 83%;
    guarded at p >= 0.1 it is 91%, the level of real handwriting (p2.warp_legibility). On the page
    a further 3-4 points are lost, so the guard is set at p >= 0.5.
    -> {user: {digit: [strokes, ...]}}"""
    from bench.b2_pot import load_recog
    from p2.page import warp
    rec, cls = load_recog(recog)
    rng = np.random.default_rng(seed)
    out = {}
    for w, u in sorted(users.items()):
        pool = {}
        for ch, st in u["kit_digits"]:
            st = [np.asarray(x, np.float64) for x in st]
            for _ in range(n):
                cand = [warp(st, rng, amp) for _ in range(tries)]
                x = torch.tensor(np.stack([render(g) for g in cand])).cuda()
                with torch.no_grad():
                    p = torch.softmax(rec(x).float(), 1)[:, cls[ch]].cpu().numpy()
                ok = np.flatnonzero(p >= keep_p)
                pool.setdefault(ch, []).append(cand[ok[0]] if len(ok) else cand[int(p.argmax())])
        out[w] = pool
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", type=int, default=6)
    ap.add_argument("--keep-p", type=float, default=0.1)
    ap.add_argument("--min-keep", type=int, default=2)
    ap.add_argument("--recog", default="runs/b2/recog.pt")
    ap.add_argument("--temp-zh", type=float, default=0.45)
    ap.add_argument("--temp-en", type=float, default=0.45)
    ap.add_argument("--warp-only", action="store_true", help="only (re)build the guarded warp pool of the kit digits in OUT")
    args = ap.parse_args()
    users = pickle.load(open(USERS, "rb"))
    if args.warp_only:
        out = pickle.load(open(OUT, "rb"))
        for w, pool in warp_pool(users, args.recog).items():
            out[w]["own_warp"] = pool
        pickle.dump(out, open(OUT, "wb"))
        print("added own_warp to", OUT)
        return
    zh_content = pickle.load(open(ZH_CONTENT, "rb"))
    en_content = pickle.load(open(f"{EN}/English_content.pkl", "rb"))
    need = characters()
    zh_chars = sorted(c for c in need if c in zh_content and "一" <= c <= "鿿")
    en_chars = sorted(c for c in need if c in en_content and c.isascii() and c.isalnum())
    print(f"{len(zh_chars)} Chinese: {''.join(zh_chars)}\n{len(en_chars)} letters/digits: {''.join(en_chars)}", flush=True)
    zh = load_sdt("configs/CHINESE_CASIA.yml", os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"))
    out = {}
    for n, (w, u) in enumerate(sorted(users.items())):
        out[w] = {"cjk": {c: [] for c in zh_chars}, "en": {c: [] for c in en_chars}}
        for v in range(args.variants):
            for c, s in run(zh, u["zh_style"], zh_content, zh_chars, args.temp_zh, 120, seed=v).items():
                out[w]["cjk"][c].append(s)
        print(f"{n + 1}/{len(users)} {w} Chinese done", flush=True)
    del zh
    torch.cuda.empty_cache()
    en = load_sdt("configs/English_CASIA.yml", "data/sdt_en/checkpoint-iter91999.pth")
    for n, (w, u) in enumerate(sorted(users.items())):
        dg = [render(s, width=1) for _, s in u["kit_digits"]]
        if not dg:
            dg = [render(s, width=1) for s in u["held_zh"][:15]]       # no digits at all: fall back to Chinese
        style = np.stack([dg[i % len(dg)] for i in range(15)]).astype(np.uint8)
        for v in range(args.variants):
            for c, s in run(en, style, en_content, en_chars, args.temp_en, 120, seed=v).items():
                out[w]["en"][c].append(s)
    filter_variants(out, args.recog, args.keep_p, args.min_keep)
    for w, pool in warp_pool(users, args.recog).items():
        out[w]["own_warp"] = pool
    pickle.dump(out, open(OUT, "wb"))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
