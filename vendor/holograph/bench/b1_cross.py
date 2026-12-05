"""B1: from a writer's Chinese characters, write their letters and digits.

CASIA-OLHWDB writers wrote both Chinese characters and the 62 letters and digits (SDT
authors' CASIA_CHINESE / CASIA_ENGLISH packages, same writer ids). For each writer w and
each test character c, a method produces c "in w's style" from w's 15 reference glyphs;
among all writers' REAL glyphs of c, w's own is ranked by distance to the output
(0 = nearest, 1 = farthest, random 0.5). Control: the same method run with another
writer's references. Distance: symmetric chamfer between ink pixels, each glyph fitted to
its own box. Real and generated glyphs are drawn by the same renderer.

Methods
  default      MathWriting medoid glyph, the same for everyone (sanity check, ~0.5)
  sdt_zh       SDT English model, style = the writer's 15 Chinese characters (cross-script, zero-shot)
  ret_zh       borrow the real glyph of the writer whose Chinese is closest (donor left out of the gallery)
  sdt_en       SDT English model, style = 15 of the writer's own letters/digits (same-script ceiling)
  ret_en       borrow from the writer whose other letters/digits are closest (same-script ceiling)
Diagnostic: Mantel correlation between writers' Chinese distances and their Latin distances.

  python -m bench.b1_cross --zh-dirs data/casia_zh/style data/casia_zh/style_other
"""
import argparse
import glob
import json
import os
import pickle
import random
import sys

import lmdb
import numpy as np
import torch
from PIL import Image, ImageDraw
from p1.paths import sdt_data

SDT = os.environ.get("FN_SDT", "third_party/sdt")   # SDT code and checkpoints (https://github.com/dailenson/SDT)
EN = sdt_data("CASIA_ENGLISH")   # p1.paths: data/sdt/CASIA_ENGLISH or the SDT archive layout
TEST = list("xyzabcnijkt0123456789")                       # the letters/digits formulas use most
N_PTS = 200


# ---------- glyphs -> images -> points ----------

def strokes_of(coords):
    """CASIA (N, 5) absolute x, y, pen_down, stroke_end, char_end -> strokes."""
    c = np.asarray(coords, np.float64)
    out, start = [], 0
    for i in range(len(c)):
        if c[i, 3] == 1 or c[i, 4] == 1 or i == len(c) - 1:
            out.append(c[start:i + 1, :2])
            start = i + 1
            if c[i, 4] == 1:
                break
    return [s for s in out if len(s)]


def sdt_strokes(pred):
    """SDT output (L, 5) of dx, dy, p_down, p_up, end -> absolute strokes."""
    p = np.asarray(pred, np.float64)
    end = np.where(p[:, 4] == 1)[0]
    if len(end):
        p = p[:end[0]]
    xy = np.cumsum(p[:, :2], 0)
    cuts = np.where(p[:, 3] == 1)[0] + 1
    return [s for s in np.split(xy, cuts) if len(s)]


def render(strokes, size=64, board=4, width=2):
    img = Image.new("L", (size, size), 255)
    strokes = [s for s in strokes if len(s)]
    if not strokes:
        return np.asarray(img)
    p = np.concatenate(strokes)
    lo, hi = p.min(0), p.max(0)
    scale = (size - 2 * board) / max((hi - lo).max(), 1e-6)
    off = (size - (hi - lo) * scale) / 2
    d = ImageDraw.Draw(img)
    for s in strokes:
        q = [tuple(v) for v in (s - lo) * scale + off]
        if len(q) == 1:
            q = q * 2
        d.line(q, fill=0, width=width)
    return np.asarray(img)


def points(img, rng):
    """Exactly N_PTS ink pixels, centred and scaled by the larger side of their box."""
    ys, xs = np.nonzero(np.asarray(img) < 128)
    if len(xs) == 0:
        return np.zeros((N_PTS, 2), np.float32)
    p = np.stack([xs, ys], 1).astype(np.float32)
    lo, hi = p.min(0), p.max(0)
    p = (p - (lo + hi) / 2) / max((hi - lo).max(), 1.0)
    return p[rng.choice(len(p), N_PTS, replace=len(p) < N_PTS)]


def chamfer(a, b):
    """Batched symmetric chamfer: a (..., n, 2), b (..., m, 2) -> (...)."""
    d = torch.cdist(a, b)
    return d.min(-1).values.mean(-1) + d.min(-2).values.mean(-1)


def chamfer_matrix(P, Q, chunk=48):
    """P (A, n, 2), Q (B, n, 2) -> (A, B) chamfer distances."""
    out = torch.empty(len(P), len(Q), device=P.device)
    for i in range(0, len(P), chunk):
        a = P[i:i + chunk]
        for j in range(0, len(Q), chunk):
            b = Q[j:j + chunk]
            out[i:i + chunk, j:j + chunk] = chamfer(a[:, None].expand(-1, len(b), -1, -1),
                                                    b[None].expand(len(a), -1, -1, -1))
    return out


# ---------- data ----------

def load_latin():
    """{writer: {char: strokes}} from both splits, and the SDT English train/test writer sets."""
    out, split_of = {}, {}
    for split in ("train", "test"):
        env = lmdb.open(f"{EN}/{split}", readonly=True, lock=False)
        with env.begin() as t:
            for i in range(int(t.get(b"num_sample"))):
                r = pickle.loads(t.get(str(i).encode()))
                w = r["fname"].split(".")[0]
                out.setdefault(w, {})[r["tag_char"]] = strokes_of(r["coordinates"])
                split_of[w] = split
    return out, split_of


def load_chinese(dirs):
    out = {}
    for d in dirs:
        for path in sorted(glob.glob(os.path.join(d, "*.pkl"))):
            rows = pickle.load(open(path, "rb"))
            out[os.path.basename(path)[:-4]] = {r["label"]: r["img"] for r in rows}
    return out


# ---------- SDT ----------

def sdt_model(ckpt, cfg_file):
    sys.path.insert(0, SDT)
    from parse_config import cfg, cfg_from_file, assert_and_infer_cfg
    from models.model import SDT_Generator
    cfg_from_file(os.path.join(SDT, cfg_file))
    assert_and_infer_cfg()
    m = SDT_Generator(num_encoder_layers=cfg.MODEL.ENCODER_LAYERS, num_head_layers=cfg.MODEL.NUM_HEAD_LAYERS,
                      wri_dec_layers=cfg.MODEL.WRI_DEC_LAYERS, gly_dec_layers=cfg.MODEL.GLY_DEC_LAYERS)
    m.load_state_dict(torch.load(ckpt, map_location="cpu", weights_only=False))
    return m.cuda().eval()


def sdt_generate(model, style_sets, content, chars, temp, seed=0):
    """style_sets: list of (15, 64, 64) uint8 arrays, one per writer -> list of {char: strokes}."""
    k = len(chars)
    s = torch.tensor(np.stack(style_sets)[:, :, None] / 255.0, dtype=torch.float32).cuda()      # (W, 15, 1, 64, 64)
    s = s.repeat_interleave(k, 0)
    c = torch.tensor(np.stack([content[ch] for ch in chars])[:, None] / 255.0, dtype=torch.float32).cuda()
    c = c.repeat(len(style_sets), 1, 1, 1)
    torch.manual_seed(seed)
    with torch.no_grad():
        pred = model.inference(s, c, 120, temp).cpu().numpy()
    return [{ch: sdt_strokes(pred[i * k + j]) for j, ch in enumerate(chars)} for i in range(len(style_sets))]


# ---------- scoring ----------

def rank_scores(gen_pts, real_pts, writers, own_of, exclude=None):
    """gen_pts {(w, c): pts}; real_pts {c: (N, n, 2) over writers}. Rank of own_of[(w, c)]'s
    real glyph among the gallery (all writers minus exclude[(w, c)]). Returns {(w, c): (rank, top1)}."""
    idx = {w: i for i, w in enumerate(writers)}
    out = {}
    for (w, c), q in gen_pts.items():
        d = chamfer(q[None, None].expand(len(writers), -1, -1, -1)[:, 0], real_pts[c]).cpu().numpy()
        keep = np.ones(len(writers), bool)
        ex = (exclude or {}).get((w, c))
        for e in ([ex] if isinstance(ex, str) else (ex or ())):
            if e in idx:
                keep[idx[e]] = False
        target = idx[own_of[(w, c)]]
        dk = d[keep]
        order = np.argsort(dk)
        pos = int(np.where(np.flatnonzero(keep)[order] == target)[0][0])
        out[(w, c)] = (pos / (keep.sum() - 1), pos == 0)
    return out


def summarise(own, other, n_writers, keep=None):
    keys = sorted(k for k in own if keep is None or keep(k))
    if not keys:
        return {"n": 0}
    a = np.array([own[k][0] for k in keys])
    b = np.array([other[k][0] for k in keys])
    diff = a - b
    rng = np.random.default_rng(0)
    bs = [diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(5000)]
    return {"own_rank": float(a.mean()), "other_rank": float(b.mean()),
            "own_top1": float(np.mean([own[k][1] for k in keys])), "chance_top1": 1 / n_writers,
            "own_minus_other": float(diff.mean()),
            "ci95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], "n": len(keys)}


def mantel(A, B, perms=1000, seed=0):
    """Pearson r between the upper triangles of two distance matrices, with a permutation p-value."""
    n = len(A)
    iu = np.triu_indices(n, 1)
    r0 = np.corrcoef(A[iu], B[iu])[0, 1]
    rng = np.random.default_rng(seed)
    hits = 0
    for _ in range(perms):
        p = rng.permutation(n)
        hits += np.corrcoef(A[iu], B[p][:, p][iu])[0, 1] >= r0
    return float(r0), float((hits + 1) / (perms + 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zh-dirs", nargs="+", default=["data/casia_zh/style", "data/casia_zh/style_other"])
    ap.add_argument("--writers", type=int, default=0, help="use at most this many writers (0 = all)")
    ap.add_argument("--only-sdt-test", action="store_true", help="keep only writers in SDT English's test split")
    ap.add_argument("--sdt-en", default="data/sdt_en/checkpoint-iter91999.pth")
    ap.add_argument("--temp", type=float, default=0.45)
    ap.add_argument("--methods", default="default,sdt_zh,ret_zh,sdt_en,ret_en")
    ap.add_argument("--batch-writers", type=int, default=16)
    ap.add_argument("--mw", default="data/p1/mw_symbols_all.pkl")
    ap.add_argument("--out", default="runs/bench/b1_v0.json")
    ap.add_argument("--figure", default="runs/bench/b1_v0.png")
    args = ap.parse_args()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    methods = args.methods.split(",")
    rng = np.random.default_rng(0)

    latin, split_of = load_latin()
    zh = load_chinese(args.zh_dirs)
    en_style = load_chinese([f"{EN}/train_style_samples", f"{EN}/test_style_samples"])   # SDT's own 64x64 renderings
    writers = sorted(w for w in zh if w in latin and all(c in latin[w] for c in TEST))
    if args.only_sdt_test:
        writers = [w for w in writers if split_of[w] == "test"]
    if args.writers:
        writers = random.Random(0).sample(writers, min(args.writers, len(writers)))
        writers.sort()
    # Chinese refs: 15 characters, chosen among those most writers have; keep writers having all 15
    from collections import Counter
    cover = Counter(ch for w in writers for ch in zh[w])
    pool = [ch for ch, n in cover.most_common() if n >= 0.95 * cover.most_common(1)[0][1]]
    zh_refs = random.Random(1).sample(sorted(pool), 15)
    writers = [w for w in writers if all(ch in zh[w] for ch in zh_refs)]
    N = len(writers)
    common_zh = pool
    rest = sorted(set.intersection(*[set(latin[w]) for w in writers]) - set(TEST))
    en_refs = random.Random(2).sample(rest, 15)
    print(f"{N} writers ({sum(split_of[w] == 'test' for w in writers)} in SDT English's test split), "
          f"{len(common_zh)} Chinese characters shared by >=95% of the best-covered; zh refs {''.join(zh_refs)}; en refs {''.join(en_refs)}")

    dev = "cuda"
    T = lambda x: torch.tensor(np.asarray(x), dtype=torch.float32, device=dev)
    real_img = {c: [render(latin[w][c]) for w in writers] for c in TEST + en_refs}
    real_pts = {c: T(np.stack([points(im, rng) for im in real_img[c]])) for c in TEST + en_refs}

    # writer-to-writer style distances (Chinese refs; Latin refs), averaged over the 15 refs
    zh_pts = T(np.stack([[points(zh[w][ch], rng) for ch in zh_refs] for w in writers]))      # (N, 15, n, 2)
    D_zh = torch.stack([chamfer_matrix(zh_pts[:, k], zh_pts[:, k]) for k in range(15)]).mean(0).cpu().numpy()
    D_en = torch.stack([chamfer_matrix(real_pts[c], real_pts[c]) for c in en_refs]).mean(0).cpu().numpy()
    D_test = torch.stack([chamfer_matrix(real_pts[c], real_pts[c]) for c in TEST]).mean(0).cpu().numpy()
    res = {"writers": writers, "zh_refs": zh_refs, "en_refs": en_refs, "test": TEST,
           "sdt_en_test_split": [w for w in writers if split_of[w] == "test"]}
    res["mantel_zh_vs_test"] = mantel(D_zh, D_test)
    res["mantel_en_vs_test"] = mantel(D_en, D_test)
    print("Mantel r (p): Chinese refs vs test letters", res["mantel_zh_vs_test"],
          "; other letters vs test letters", res["mantel_en_vs_test"])

    rng_ctl = random.Random(3)
    other_of = {w: rng_ctl.choice([v for v in writers if v != w]) for w in writers}
    gens = {}                                  # method -> {writer: {char: strokes}} (style = that writer)
    model = None
    for m in methods:
        if m == "default":
            mw = pickle.load(open(args.mw, "rb"))
            first = lambda v: v[0]["strokes"] if isinstance(v[0], dict) else v[0]
            missing = [c for c in TEST if c not in mw]
            if missing:
                print("default pool lacks", missing)
            gens[m] = {w: {c: first(mw[c]) if c in mw else [] for c in TEST} for w in writers}
        elif m in ("sdt_zh", "sdt_en"):
            if model is None:
                content = pickle.load(open(f"{EN}/English_content.pkl", "rb"))
                model = sdt_model(args.sdt_en, "configs/English_CASIA.yml")
            gens[m] = {}
            refs_of = lambda w: [zh[w][ch] for ch in zh_refs] if m == "sdt_zh" else \
                [en_style[w][c] if c in en_style.get(w, {}) else render(latin[w][c]) for c in en_refs]
            B = args.batch_writers
            for i in range(0, N, B):
                chunk = writers[i:i + B]
                for w, g in zip(chunk, sdt_generate(model, [np.stack(refs_of(w)) for w in chunk], content, TEST,
                                                    args.temp, seed=i)):
                    gens[m][w] = g
                print(f"  {m}: {min(i + B, N)}/{N} writers", flush=True)
        elif m in ("ret_zh", "ret_en"):
            D = D_zh if m == "ret_zh" else D_en
            gens[m] = {}
            for i, w in enumerate(writers):
                d = D[i].copy()
                d[i] = np.inf
                donor = writers[int(np.argmin(d))]
                gens[m][w] = {"donor": donor, **{c: latin[donor][c] for c in TEST}}

    res["methods"] = {}
    for m, g in gens.items():
        gen_pts = {}
        for w in writers:
            for c in TEST:
                gen_pts[(w, c)] = T(points(render(g[w][c]), rng))
        own_of = {(w, c): w for w in writers for c in TEST}
        if m.startswith("ret"):
            # own: w's nearest donor, gallery without that donor. other: a random writer's
            # nearest donor (i.e. pretend w is that writer), gallery without that donor.
            own = rank_scores({(w, c): gen_pts[(w, c)] for w in writers for c in TEST}, real_pts, writers, own_of,
                              exclude={(w, c): g[w]["donor"] for w in writers for c in TEST})
            oth_pts, oth_ex = {}, {}
            for w in writers:
                o = other_of[w]
                for c in TEST:
                    donor = g[o]["donor"] if g[o]["donor"] != w else o
                    oth_pts[(w, c)] = T(points(render(latin[donor][c]), rng))
                    oth_ex[(w, c)] = donor
            other = rank_scores(oth_pts, real_pts, writers, own_of, exclude=oth_ex)
        else:
            own = rank_scores(gen_pts, real_pts, writers, own_of)
            other = rank_scores({(w, c): gen_pts[(other_of[w], c)] for w in writers for c in TEST},
                                real_pts, writers, own_of)
        res["methods"][m] = summarise(own, other, N)
        for split in ("train", "test"):
            sub = summarise(own, other, N, keep=lambda k, s=split: split_of[k[0]] == s)
            if sub["n"]:
                res["methods"][m][f"sdt_en_{split}_writers"] = sub
        print(m, json.dumps(res["methods"][m]))
    json.dump(res, open(args.out, "w"), indent=1, ensure_ascii=False)
    print("wrote", args.out)

    if args.figure:
        k = 12
        show = writers[:4]
        rows = []
        for w in show:
            rows.append((f"{w} Chinese refs", [zh[w][ch] for ch in zh_refs[:k]]))
            rows.append((f"{w} real", [render(latin[w][c]) for c in TEST[:k]]))
            for m in ("sdt_zh", "sdt_en"):
                if m in gens:
                    rows.append((f"{w} {m}", [render(gens[m][w][c]) for c in TEST[:k]]))
        cell, lab = 72, 130
        from PIL import ImageFont
        sheet = Image.new("L", (lab + cell * k, cell * len(rows)), 255)
        d = ImageDraw.Draw(sheet)
        for r, (name, imgs) in enumerate(rows):
            d.text((6, r * cell + cell // 2 - 6), name, fill=90, font=ImageFont.load_default())
            for j, im in enumerate(imgs):
                sheet.paste(Image.fromarray(np.asarray(im, np.uint8)).resize((cell - 6, cell - 6)), (lab + j * cell + 3, r * cell + 3))
        sheet.save(args.figure)
        print("wrote", args.figure)


if __name__ == "__main__":
    main()
