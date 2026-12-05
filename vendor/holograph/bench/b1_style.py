"""B1 v2: learn a writer-style embedding shared by Chinese characters and Latin letters.

Two sets of glyph images from the same writer -- 15 Chinese characters, 15 letters/digits
-- should map close together; sets from different writers far apart (InfoNCE). Trained only
on writers in SDT English's train split; evaluated on the B1 test writers (the 137 of the
689-writer B1 gallery in SDT English's test split), whose Latin and Chinese the model never saw.

Use at test time: embed the test writer's 15 Chinese reference characters, find the
training writers whose letters embed closest, and write with their real letters (k = 1:
the nearest donor's glyph; k > 1: per character, the medoid of the k donors' glyphs).
Scored exactly like bench/b1_cross.py (same gallery, refs and test characters).

  python -m bench.b1_style cache
  python -m bench.b1_style train
  python -m bench.b1_style eval
"""
import argparse
import glob
import json
import os
import pickle
import random

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from p1.paths import sdt_data
from .b1_cross import (EN, TEST, chamfer, chamfer_matrix, load_latin, points, rank_scores,
                       render, summarise)

ZH = sdt_data("CASIA_CHINESE") + "/train_style_samples"   # p1.paths: data/sdt/CASIA_CHINESE or the SDT archive layout
CACHE = "data/bench/b1_cache.pkl"
V1 = "runs/bench/b1_v1.json"
K_ZH = 400            # Chinese characters kept per writer in the cache (plus the 15 B1 refs)


# ---------- data ----------

def build_cache(args):
    v1 = json.load(open(V1))
    zh_refs = v1["zh_refs"]
    _, split_of = load_latin()
    en_style = {}
    for d in ("train_style_samples", "test_style_samples"):
        for path in glob.glob(f"{EN}/{d}/*.pkl"):
            en_style[os.path.basename(path)[:-4]] = {r["label"]: r["img"] for r in pickle.load(open(path, "rb"))}
    out = {"split": {}, "zh": {}, "zh_labels": {}, "en": {}, "en_labels": {}, "zh_refs": zh_refs}
    rng = random.Random(0)
    paths = sorted(glob.glob(f"{ZH}/*.pkl"))
    for i, path in enumerate(paths):
        w = os.path.basename(path)[:-4]
        if w not in en_style or w not in split_of:
            continue
        rows = {r["label"]: r["img"] for r in pickle.load(open(path, "rb"))}
        keep = [c for c in zh_refs if c in rows]
        rest = [c for c in rows if c not in zh_refs]
        keep += rng.sample(rest, min(K_ZH, len(rest)))
        out["zh"][w] = np.stack([rows[c] for c in keep]).astype(np.uint8)
        out["zh_labels"][w] = keep
        labs = sorted(en_style[w])
        out["en"][w] = np.stack([en_style[w][c] for c in labs]).astype(np.uint8)
        out["en_labels"][w] = labs
        out["split"][w] = split_of[w]
        if i % 100 == 0:
            print(f"  {i}/{len(paths)}", flush=True)
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    pickle.dump(out, open(CACHE, "wb"), protocol=4)
    n = {s: sum(v == s for v in out["split"].values()) for s in ("train", "test")}
    print(f"cached {len(out['zh'])} writers {n} -> {CACHE}")


# ---------- model ----------

class Encoder(nn.Module):
    """Shared glyph CNN, one set-pooling head per script, unit-norm 128-d writer embedding."""

    def __init__(self, d=256, out=128):
        super().__init__()
        def block(i, o):
            return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(),
                                 nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(), nn.MaxPool2d(2))
        self.cnn = nn.Sequential(block(1, 32), block(32, 64), block(64, 128), block(128, d),
                                 nn.AdaptiveAvgPool2d(1), nn.Flatten())
        self.head = nn.ModuleDict({s: nn.Sequential(nn.Linear(2 * d, d), nn.ReLU(), nn.Linear(d, out))
                                   for s in ("zh", "en")})

    def forward(self, imgs, script):
        """imgs (B, K, 64, 64) uint8 -> (B, out)."""
        B, K = imgs.shape[:2]
        x = 1.0 - imgs.float().view(B * K, 1, 64, 64) / 255.0          # ink = 1
        f = self.cnn(x).view(B, K, -1)
        f = torch.cat([f.mean(1), f.std(1)], 1)
        return F.normalize(self.head[script](f), dim=1)


def info_nce(a, b, t):
    logits = a @ b.T / t
    y = torch.arange(len(a), device=a.device)
    return (F.cross_entropy(logits, y) + F.cross_entropy(logits.T, y)) / 2


def sample_set(arr, k, rng, exclude_idx=()):
    idx = [i for i in range(len(arr)) if i not in exclude_idx]
    return arr[rng.choice(idx, k, replace=False)]


def retrieval(qa, qb):
    """Rank of the matching row of qb for each row of qa (cosine); returns mean normalised rank, top-1."""
    sim = qa @ qb.T
    own = sim.diag()[:, None]
    rank = (sim > own).sum(1).float()
    return float((rank / (len(qa) - 1)).mean()), float((rank == 0).float().mean())


def train(args):
    C = pickle.load(open(CACHE, "rb"))
    test_set = set(json.load(open(V1))["sdt_en_test_split"])
    train_w = sorted(w for w, s in C["split"].items() if s == "train")
    random.Random(0).shuffle(train_w)
    n_val = len(train_w) // 10
    val_w, tr_w = sorted(train_w[:n_val]), sorted(train_w[n_val:])
    assert not test_set & set(train_w)
    print(f"{len(tr_w)} training writers, {len(val_w)} validation writers (both from SDT English's train split)")
    test_idx = {w: {i for i, c in enumerate(C["en_labels"][w]) if c in TEST} for w in C["en"]}
    dev = "cuda"
    model = Encoder().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    rng = np.random.default_rng(0)

    def batch(ws, k=15):
        zh = np.stack([sample_set(C["zh"][w], k, rng) for w in ws])
        zh2 = np.stack([sample_set(C["zh"][w], k, rng) for w in ws])
        en = np.stack([sample_set(C["en"][w], k, rng, test_idx[w]) for w in ws])     # never the test letters
        en2 = np.stack([sample_set(C["en"][w], k, rng, test_idx[w]) for w in ws])
        T = lambda x: torch.tensor(x, device=dev)
        return T(zh), T(zh2), T(en), T(en2)

    @torch.no_grad()
    def evaluate(ws, reps=4):
        model.eval()
        r = []
        for _ in range(reps):
            zh, _, en, _ = batch(ws)
            r.append(retrieval(model(zh, "zh"), model(en, "en")))
        model.train()
        return float(np.mean([x[0] for x in r])), float(np.mean([x[1] for x in r]))

    best, hist = 1.0, []
    for step in range(1, args.steps + 1):
        ws = list(rng.choice(tr_w, args.batch, replace=False))
        zh, zh2, en, en2 = batch(ws)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            ez, ez2, ee, ee2 = model(zh, "zh"), model(zh2, "zh"), model(en, "en"), model(en2, "en")
        ez, ez2, ee, ee2 = ez.float(), ez2.float(), ee.float(), ee2.float()
        loss = info_nce(ez, ee, args.t) + args.w_same * (info_nce(ez, ez2, args.t) + info_nce(ee, ee2, args.t))
        opt.zero_grad()
        loss.backward()
        opt.step()
        if step % args.eval_every == 0:
            vr, vt = evaluate(val_w)
            hist.append({"step": step, "loss": float(loss), "val_rank": vr, "val_top1": vt})
            print(f"step {step} loss {loss.item():.3f} val zh->en rank {vr:.3f} top1 {vt:.3f} "
                  f"(chance 0.5, {1 / len(val_w):.3f})", flush=True)
            if vr < best:
                best = vr
                torch.save({"model": model.state_dict(), "step": step, "val_rank": vr, "args": vars(args)}, args.ckpt)
    json.dump(hist, open(args.ckpt + ".hist.json", "w"), indent=1)
    print("best val rank", best, "->", args.ckpt)


# ---------- evaluation ----------

@torch.no_grad()
def evaluate_b1(args):
    C = pickle.load(open(CACHE, "rb"))
    v1 = json.load(open(V1))
    gallery, zh_refs, en_refs = v1["writers"], v1["zh_refs"], v1["en_refs"]
    test_w = sorted(v1["sdt_en_test_split"])
    latin, split_of = load_latin()
    donors = sorted(w for w, s in C["split"].items() if s == "train" and all(c in latin.get(w, {}) for c in TEST)
                    and all(c in C["zh_labels"][w] for c in zh_refs) and all(c in C["en_labels"][w] for c in en_refs))
    dev = "cuda"
    ck = torch.load(args.ckpt, map_location=dev)
    model = Encoder().to(dev)
    model.load_state_dict(ck["model"])
    model.eval()
    print(f"checkpoint step {ck['step']} (val rank {ck['val_rank']:.3f}); {len(test_w)} test writers, "
          f"{len(donors)} donor writers, gallery {len(gallery)}")
    T = lambda x: torch.tensor(np.asarray(x), device=dev)

    def zh_set(w):
        lab = C["zh_labels"][w]
        return C["zh"][w][[lab.index(c) for c in zh_refs]]

    def en_set(w, chars):
        lab = C["en_labels"][w]
        return C["en"][w][[lab.index(c) for c in chars]]

    def embed(ws, script, sets):
        out = []
        for i in range(0, len(ws), 64):
            out.append(model(T(np.stack([sets(w) for w in ws[i:i + 64]])), script))
        return torch.cat(out)

    res = {"checkpoint_step": ck["step"], "test_writers": len(test_w), "donors": len(donors)}
    q_zh = embed(test_w, "zh", zh_set)
    q_en = embed(test_w, "en", lambda w: en_set(w, en_refs))
    # donor Latin embedding: their letters other than the test characters
    d_en = embed(donors, "en", lambda w: en_set(w, [c for c in C["en_labels"][w] if c not in TEST][:15]))
    t_en_test = embed(test_w, "en", lambda w: en_set(w, [c for c in C["en_labels"][w] if c not in TEST][:15]))
    res["retrieval_test_zh_to_en"] = dict(zip(("mean_rank", "top1"), retrieval(q_zh, t_en_test)))
    print("cross-script retrieval among test writers (zh -> en):", res["retrieval_test_zh_to_en"],
          f"chance 0.5 / {1 / len(test_w):.4f}")

    rng = np.random.default_rng(0)
    real_pts = {c: T(np.stack([points(render(latin[w][c]), rng) for w in gallery])).float() for c in TEST}
    donor_pts = {c: T(np.stack([points(render(latin[w][c]), rng) for w in donors])).float() for c in TEST}

    # chamfer-based baselines restricted to the same donors (as in b1_cross ret_zh / ret_en)
    zh_pts_t = T(np.stack([[points(img, rng) for img in zh_set(w)] for w in test_w])).float()
    zh_pts_d = T(np.stack([[points(img, rng) for img in zh_set(w)] for w in donors])).float()
    D_zh = torch.stack([chamfer_matrix(zh_pts_t[:, k], zh_pts_d[:, k]) for k in range(15)]).mean(0)
    en_ref_pts_t = {c: T(np.stack([points(render(latin[w][c]), rng) for w in test_w])).float() for c in en_refs}
    en_ref_pts_d = {c: T(np.stack([points(render(latin[w][c]), rng) for w in donors])).float() for c in en_refs}
    D_en = torch.stack([chamfer_matrix(en_ref_pts_t[c], en_ref_pts_d[c]) for c in en_refs]).mean(0)

    scores = {
        "ret_zh_chamfer": D_zh,
        "ret_en_chamfer": D_en,
        "learned_zh": -(q_zh @ d_en.T),
        "learned_en": -(q_en @ d_en.T),
    }
    rng_ctl = random.Random(3)
    other_of = {w: rng_ctl.choice([v for v in test_w if v != w]) for w in test_w}
    own_of = {(w, c): w for w in test_w for c in TEST}
    res["methods"] = {}
    for name, D in scores.items():
        order = torch.argsort(D, 1).cpu().numpy()                            # (test, donors)
        for k in args.ks:
            def glyphs(i):
                """Per test character: points of the chosen glyph and the donor it came from."""
                top = order[i, :k]
                out = {}
                for c in TEST:
                    P = donor_pts[c][top]
                    if k == 1:
                        j = 0
                    else:
                        M = chamfer_matrix(P, P)
                        j = int(M.sum(1).argmin())
                    out[c] = (P[j], donors[top[j]])
                return out
            g = {w: glyphs(i) for i, w in enumerate(test_w)}
            own = rank_scores({(w, c): g[w][c][0] for w in test_w for c in TEST}, real_pts, gallery, own_of,
                              exclude={(w, c): g[w][c][1] for w in test_w for c in TEST})
            other = rank_scores({(w, c): g[other_of[w]][c][0] for w in test_w for c in TEST}, real_pts, gallery,
                                own_of, exclude={(w, c): g[other_of[w]][c][1] for w in test_w for c in TEST})
            key = f"{name}_k{k}"
            res["methods"][key] = summarise(own, other, len(gallery))
            print(key, json.dumps(res["methods"][key]), flush=True)
    json.dump(res, open(args.out, "w"), indent=1)
    print("wrote", args.out)


@torch.no_grad()
def generate_b1(args):
    """SDT English writes the test characters with, as its 15 style images, letters borrowed
    from the k training writers whose letters the learned embedding puts closest to the test
    writer's Chinese (15/k letters from each). The k donors are left out of the gallery."""
    from .b1_cross import sdt_generate, sdt_model
    C = pickle.load(open(CACHE, "rb"))
    v1 = json.load(open(V1))
    gallery, zh_refs, en_refs = v1["writers"], v1["zh_refs"], v1["en_refs"]
    test_w = sorted(v1["sdt_en_test_split"])
    latin, _ = load_latin()
    donors = sorted(w for w, s in C["split"].items() if s == "train" and all(c in latin.get(w, {}) for c in TEST)
                    and all(c in C["zh_labels"][w] for c in zh_refs) and all(c in C["en_labels"][w] for c in en_refs))
    dev = "cuda"
    ck = torch.load(args.ckpt, map_location=dev, weights_only=False)
    enc = Encoder().to(dev)
    enc.load_state_dict(ck["model"])
    enc.eval()
    T = lambda x: torch.tensor(np.asarray(x), device=dev)
    img = lambda w, script, c: C[script][w][C[f"{script}_labels"][w].index(c)]

    def embed(ws, script, chars_of):
        return torch.cat([enc(T(np.stack([np.stack([img(w, script, c) for c in chars_of(w)]) for w in ws[i:i + 64]])), script)
                          for i in range(0, len(ws), 64)])
    q = embed(test_w, "zh", lambda w: zh_refs)
    d = embed(donors, "en", lambda w: [c for c in C["en_labels"][w] if c not in TEST][:15])
    order = torch.argsort(-(q @ d.T), 1).cpu().numpy()
    rng_r = np.random.default_rng(1)
    rand_order = np.stack([rng_r.permutation(len(donors)) for _ in test_w])

    content = pickle.load(open(f"{EN}/English_content.pkl", "rb"))
    sdt = sdt_model(args.sdt_en, "configs/English_CASIA.yml")
    rng = np.random.default_rng(0)
    real_pts = {c: T(np.stack([points(render(latin[w][c]), rng) for w in gallery])).float() for c in TEST}
    rng_ctl = random.Random(3)
    other_of = {w: rng_ctl.choice([v for v in test_w if v != w]) for w in test_w}
    own_of = {(w, c): w for w in test_w for c in TEST}
    res, samples = {"checkpoint_step": ck["step"], "methods": {}}, {}
    variants = [(f"sdt_learned_k{k}", order, k) for k in args.ks] + [(f"sdt_random_k{k}", rand_order, k) for k in args.ks]
    for name, ordr, k in variants:
        styles, used = [], {}
        for i, w in enumerate(test_w):
            ds = [donors[j] for j in ordr[i, :k]]
            used[w] = ds
            styles.append(np.stack([img(ds[j % k], "en", c) for j, c in enumerate(en_refs)]))
        gen = {}
        for i in range(0, len(test_w), 32):
            for w, g in zip(test_w[i:i + 32], sdt_generate(sdt, styles[i:i + 32], content, TEST, args.temp, seed=i)):
                gen[w] = g
        samples[name] = gen
        pts = {(w, c): T(points(render(gen[w][c]), rng)).float() for w in test_w for c in TEST}
        own = rank_scores(pts, real_pts, gallery, own_of, exclude={(w, c): used[w] for w in test_w for c in TEST})
        other = rank_scores({(w, c): pts[(other_of[w], c)] for w in test_w for c in TEST}, real_pts, gallery, own_of,
                            exclude={(w, c): used[other_of[w]] for w in test_w for c in TEST})
        res["methods"][name] = summarise(own, other, len(gallery))
        print(name, json.dumps(res["methods"][name]), flush=True)
    json.dump(res, open(args.out, "w"), indent=1)
    print("wrote", args.out)

    if args.figure:
        from PIL import Image, ImageDraw, ImageFont
        zh_all = {w: C["zh"][w] for w in test_w}
        show, n = test_w[:4], 12
        best = f"sdt_learned_k{args.ks[-1] if len(args.ks) > 1 else args.ks[0]}"
        rows = []
        for w in show:
            rows.append((f"{w} Chinese (input)", [img(w, "zh", c) for c in zh_refs[:n]]))
            rows.append((f"{w} real letters", [render(latin[w][c]) for c in TEST[:n]]))
            rows.append((f"{w} sdt_learned_k1", [render(samples["sdt_learned_k1"][w][c]) for c in TEST[:n]]))
            if best != "sdt_learned_k1":
                rows.append((f"{w} {best}", [render(samples[best][w][c]) for c in TEST[:n]]))
        cell, lab = 72, 150
        sheet = Image.new("L", (lab + cell * n, cell * len(rows)), 255)
        dr = ImageDraw.Draw(sheet)
        for r, (label, ims) in enumerate(rows):
            dr.text((6, r * cell + cell // 2 - 6), label, fill=90, font=ImageFont.load_default())
            for j, im in enumerate(ims):
                sheet.paste(Image.fromarray(np.asarray(im, np.uint8)).resize((cell - 6, cell - 6)), (lab + j * cell + 3, r * cell + 3))
        sheet.save(args.figure)
        print("wrote", args.figure)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["cache", "train", "eval", "gen"])
    ap.add_argument("--ckpt", default="runs/bench/b1_style.pt")
    ap.add_argument("--steps", type=int, default=6000)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--t", type=float, default=0.1)
    ap.add_argument("--w-same", type=float, default=0.5)
    ap.add_argument("--eval-every", type=int, default=250)
    ap.add_argument("--ks", type=int, nargs="+", default=[1, 5, 20])
    ap.add_argument("--out", default="runs/bench/b1_v2.json")
    ap.add_argument("--sdt-en", default="data/sdt_en/checkpoint-iter91999.pth")
    ap.add_argument("--temp", type=float, default=0.45)
    ap.add_argument("--figure", default="")
    args = ap.parse_args()
    {"cache": build_cache, "train": train, "eval": evaluate_b1, "gen": generate_b1}[args.cmd](args)


if __name__ == "__main__":
    main()
