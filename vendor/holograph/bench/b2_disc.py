"""B2 step 2: a "same person?" discriminator, and whether matching global style fools it.

Data: CASIA-OLHWDB1.x isolated characters. Train on the official train writers, test on the 204
test writers. Glyphs are rendered at one fixed scale for everyone (no per-glyph box normalisation),
so size, aspect and slant stay visible.

Discriminator: two set encoders (the B1 v6 SetEncoder): K Chinese characters of writer A -> one
vector, a set of 10 digits -> one vector; score = cosine. Trained with InfoNCE against the other
writers' natural digits in the batch. (A joint pairwise transformer was tried first: too slow
with on-the-fly rendering and still at chance after 1000 steps.)

Test conditions (digits paired with A's Chinese), reported as AUC against A's own digits:
  random       another writer B's digits, as written
  matched      B's digits transformed (scale, aspect, shear) to the global features *predicted from
               A's Chinese* by a linear map fitted on train writers -- what the pipeline can do for
               symbols the user never wrote
  oracle       B's digits transformed to A's *real* digit global features (best case for global matching)
  own_matched  A's own digits put through the same transform to the predicted targets (checks that
               the transform itself leaves no artefacts; should be near 0.5 against own digits)
AUC 1.0 = always told apart, 0.5 = cannot tell.

  python -m bench.b2_disc train
  python -m bench.b2_disc test
"""
import argparse
import json
import pickle

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image, ImageDraw

from .b2_text import char_features, kind

POT = "data/casia_pot/chars.pkl"
CKPT = "runs/b2/disc.pt"
DIGITS = "0123456789"
SIZE = 64


def glyph_stats(strokes):
    f = char_features(strokes)
    return np.array([np.log(f["h"]), np.log(f["w"] / f["h"]), f["slant"] if np.isfinite(f["slant"]) else 0.0])


def render_fixed(strokes, px_per_unit, width=2):
    """Render at a fixed scale, centred on the glyph's box centre."""
    img = Image.new("L", (SIZE, SIZE), 255)
    P = np.concatenate(strokes)
    c = (P.min(0) + P.max(0)) / 2
    d = ImageDraw.Draw(img)
    for s in strokes:
        q = [tuple(v) for v in (s - c) * px_per_unit + SIZE / 2]
        if len(q) == 1:
            q = q * 2
        d.line(q, fill=0, width=width)
    return np.asarray(img)


def transform(strokes, cur, target):
    """Move a glyph's (log h, log aspect, slant deg) from cur to target: shear, then scale x and y."""
    P = np.concatenate(strokes)
    c = (P.min(0) + P.max(0)) / 2
    k = np.tan(np.radians(target[2])) - np.tan(np.radians(cur[2]))
    out = []
    for s in strokes:
        q = s - c
        q = np.stack([q[:, 0] - k * q[:, 1], q[:, 1]], 1)     # slant > 0 leans right; y grows downward
        out.append(q)
    P2 = np.concatenate(out)
    h2 = max(np.ptp(P2[:, 1]), 1e-3)
    w2 = max(np.ptp(P2[:, 0]), 1e-3)
    sy = np.exp(target[0]) / h2
    sx = np.exp(target[0] + target[1]) / w2
    return [q * [sx, sy] + c for q in out]


class Disc(nn.Module):
    def __init__(self, d=256, layers=3):
        super().__init__()
        def block(i, o):
            return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(),
                                 nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(), nn.MaxPool2d(2))
        self.cnn = nn.Sequential(block(1, 32), block(32, 64), block(64, 128), block(128, 192), nn.Flatten(),
                                 nn.Dropout(0.1), nn.Linear(192 * 16, d))
        self.script = nn.Parameter(torch.zeros(2, d))
        self.digit = nn.Embedding(10, d)
        self.cls = nn.Parameter(torch.randn(1, 1, d) * 0.02)
        layer = nn.TransformerEncoderLayer(d, 4, 4 * d, dropout=0.1, batch_first=True, norm_first=True)
        self.tf = nn.TransformerEncoder(layer, layers)
        self.head = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, 1))

    def forward(self, zh, dg):
        """zh (B, K, 64, 64), dg (B, 10, 64, 64) uint8 -> (B,) logits."""
        B, K = zh.shape[:2]
        x = torch.cat([zh, dg], 1).float().view(-1, 1, SIZE, SIZE)
        tok = self.cnn(1.0 - x / 255.0).view(B, K + 10, -1)
        tok = tok + torch.cat([self.script[0].expand(K, -1), self.script[1] + self.digit.weight], 0)[None]
        h = self.tf(torch.cat([self.cls.expand(B, -1, -1), tok], 1))
        return self.head(h[:, 0]).squeeze(1)


def load(args):
    D = pickle.load(open(POT, "rb"))
    data = {}
    for w, v in D["chars"].items():
        dg = {c: s for c, s in v if c in DIGITS and s}
        zh = [s for c, s in v if kind(c) == "cjk" and s]
        if len(dg) == 10 and len(zh) >= 200:
            data[w] = {"dg": [dg[c] for c in DIGITS], "zh": zh}
    hs = [np.ptp(np.concatenate(s)[:, 1]) for w in list(data)[:200] for s in data[w]["zh"][:20]]
    px = (SIZE * 0.45) / float(np.median(hs))
    return data, D["split"], px


CACHE = "data/casia_pot/disc_cache.npz"
POOL = 300


def _render_writer(args):
    w, zh, dg, px, seed = args
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(zh), POOL, replace=len(zh) < POOL)
    return w, np.stack([render_fixed(zh[i], px) for i in idx]), np.stack([render_fixed(s, px) for s in dg]), idx


def prerender(data, px, procs=16):
    import multiprocessing as mp
    ws = sorted(data)
    # spawn, not fork: forked workers would each end up copying the parent's ~4M-sample dataset
    with mp.get_context("spawn").Pool(procs) as pool:
        out = list(pool.imap(_render_writer, [(w, data[w]["zh"], data[w]["dg"], px, w) for w in ws], chunksize=4))
    np.savez(CACHE, writers=np.array([o[0] for o in out]), zh=np.stack([o[1] for o in out]),
             dg=np.stack([o[2] for o in out]), zh_idx=np.stack([o[3] for o in out]), px=px)
    print("cached", CACHE, flush=True)


def train(args):
    """Siamese set encoders (as B1 v6) trained with InfoNCE: a writer's Chinese set should match
    their own digit set against the other writers' digit sets in the batch."""
    from .b1_score import shift
    from .b1_style2 import SetEncoder, info_nce
    data, split, px = load(args)
    import os
    if not os.path.exists(CACHE):
        prerender(data, px)
    del data                                   # training only needs the rendered cache
    Cc = np.load(CACHE)
    ws = list(Cc["writers"])
    tr = np.array([i for i, w in enumerate(ws) if split[w] == "train"])
    print(f"{len(tr)} train writers, px/unit {float(Cc['px']):.3f}", flush=True)
    ZH, DG = Cc["zh"], Cc["dg"]
    rng = np.random.default_rng(0)
    dev = "cuda"
    model = SetEncoder().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.05)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, args.lr, total_steps=args.steps, pct_start=0.05)
    for step in range(1, args.steps + 1):
        b = rng.choice(tr, args.batch, replace=False)
        zh = np.stack([ZH[i][rng.choice(POOL, args.k, replace=False)] for i in b])
        dg = DG[b]
        zh = shift(zh.reshape(-1, SIZE, SIZE), rng).reshape(zh.shape)
        dg = shift(dg.reshape(-1, SIZE, SIZE), rng).reshape(dg.shape)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            z = model(torch.tensor(zh, device=dev), "zh")
            d = model(torch.tensor(dg, device=dev), "en")
        t = model.log_t.exp().clamp(0.02, 0.5)
        loss = info_nce(z.float(), d.float(), t)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        if step % 250 == 0:
            with torch.no_grad():
                acc = ((z.float() @ d.float().T).argmax(1) == torch.arange(len(b), device=dev)).float().mean().item()
            print(f"step {step} loss {loss.item():.3f} t {t.item():.3f} batch top-1 {acc:.3f} (chance {1 / len(b):.3f})",
                  flush=True)
    torch.save({"model": model.state_dict(), "px": float(Cc["px"]), "k": args.k}, args.ckpt)
    print("saved", args.ckpt)


def auc(pos, neg):
    pos, neg = np.asarray(pos), np.asarray(neg)
    return float((pos[:, None] > neg[None]).mean() + 0.5 * (pos[:, None] == neg[None]).mean())


@torch.no_grad()
def test(args):
    data, split, _ = load(args)
    ck = torch.load(args.ckpt, map_location="cuda", weights_only=False)
    px, K = ck["px"], ck["k"]
    from .b1_style2 import SetEncoder
    enc = SetEncoder().cuda()
    enc.load_state_dict(ck["model"])
    enc.eval()
    model = lambda zs, ds: (enc(zs, "zh") * enc(ds, "en")).sum(1)
    tr = sorted(w for w in data if split[w] == "train")
    te = sorted(w for w in data if split[w] == "test")
    rng = np.random.default_rng(1)
    # writer-level global stats: mean over Chinese (all), per-digit stats
    def zh_mean(w):
        idx = rng.choice(len(data[w]["zh"]), min(300, len(data[w]["zh"])), replace=False)
        return np.mean([glyph_stats(data[w]["zh"][i]) for i in idx], 0)
    stats = {w: {"zh": zh_mean(w), "dg": np.stack([glyph_stats(s) for s in data[w]["dg"]])} for w in tr + te}
    # linear map: digit-class stats ~ a + B * zh_mean, per digit class and per stat (fit on train writers)
    Xtr = np.stack([np.append(stats[w]["zh"], 1.0) for w in tr])
    coef = {}
    for c in range(10):
        Y = np.stack([stats[w]["dg"][c] for w in tr])
        coef[c] = np.linalg.lstsq(Xtr, Y, rcond=None)[0]
    pred = {w: np.stack([np.append(stats[w]["zh"], 1.0) @ coef[c] for c in range(10)]) for w in te}
    r2 = {}
    for j, n in enumerate(["log_h", "log_aspect", "slant"]):
        yt = np.concatenate([stats[w]["dg"][:, j] for w in te]); yp = np.concatenate([pred[w][:, j] for w in te])
        r2[n] = float(np.corrcoef(yt, yp)[0, 1])
    print("predicting digit stats from Chinese on test writers, r:", r2, flush=True)

    def score(w, digit_sets):
        out = []
        for rep in range(args.reps):
            r = np.random.default_rng(rep * 7919 + w)
            zh = np.stack([render_fixed(data[w]["zh"][i], px) for i in r.choice(len(data[w]["zh"]), K, replace=False)])
            for dg in digit_sets:
                out.append((zh, np.stack([render_fixed(s, px) for s in dg])))
        zs = torch.tensor(np.stack([a for a, _ in out]), device="cuda")
        ds = torch.tensor(np.stack([b for _, b in out]), device="cuda")
        return model(zs, ds).float().cpu().numpy().reshape(args.reps, len(digit_sets)).mean(0)

    cond = {k: [] for k in ("own", "random", "matched", "oracle", "own_matched")}
    for a, w in enumerate(te):
        b = te[(a + 1 + rng.integers(0, len(te) - 1)) % len(te)]
        own = data[w]["dg"]
        oth = data[b]["dg"]
        matched = [transform(s, stats[b]["dg"][c], pred[w][c]) for c, s in enumerate(oth)]
        oracle = [transform(s, stats[b]["dg"][c], stats[w]["dg"][c]) for c, s in enumerate(oth)]
        own_m = [transform(s, stats[w]["dg"][c], pred[w][c]) for c, s in enumerate(own)]
        sc = score(w, [own, oth, matched, oracle, own_m])
        for k, v in zip(cond, sc):
            cond[k].append(float(v))
    res = {"n_test_writers": len(te), "predict_r": r2, "auc_vs_own": {}}
    bs = np.random.default_rng(0)
    for k in ("random", "matched", "oracle", "own_matched"):
        val = auc(cond["own"], cond[k])
        boots = []
        n = len(te)
        for _ in range(500):
            i = bs.integers(0, n, n)
            boots.append(auc(np.array(cond["own"])[i], np.array(cond[k])[i]))
        res["auc_vs_own"][k] = {"auc": val, "ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]}
        print(f"AUC own vs {k:12s} {val:.3f} [{res['auc_vs_own'][k]['ci95'][0]:.3f}, {res['auc_vs_own'][k]['ci95'][1]:.3f}]",
              flush=True)
    res["scores"] = cond
    json.dump(res, open(args.out, "w"), indent=1)
    print("wrote", args.out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["train", "test"])
    ap.add_argument("--ckpt", default=CKPT)
    ap.add_argument("--steps", type=int, default=6000)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--k", type=int, default=20)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--reps", type=int, default=4)
    ap.add_argument("--out", default="runs/b2/disc_test.json")
    args = ap.parse_args()
    {"train": train, "test": test}[args.cmd](args)


if __name__ == "__main__":
    main()
