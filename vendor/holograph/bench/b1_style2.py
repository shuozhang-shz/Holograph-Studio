"""B1 v6: a stronger cross-script writer embedding, to test whether ~0.30 is a real ceiling.

Changes from v2 (bench/b1_style.py):
  - glyph CNN keeps the 4x4 layout (no global pooling), 384-d glyph tokens;
  - a 2-layer transformer pools each set (per-script CLS token) instead of mean+std,
    so any set size works, including 1;
  - training sets vary in size: 10..60 Chinese characters, 5..30 letters (v2: 15 and 15);
  - two views per script per writer: zh<->en InfoNCE on both pairs plus zh<->zh, en<->en;
  - translation augmentation, cosine schedule, learnable temperature, longer training.
Same writers as v2: SDT English's train split only (735 train / 81 val, same split);
the 21 test characters are never used as training letters.

Evaluation (eval): like `b1_score curve` -- the test writer's n Chinese characters pick the
nearest of 552 donors (each described by its 41 non-test letters), the donor's real letters
are borrowed, and the v4 learned scorer ranks the true writer among the 137 unseen writers.

  python -m bench.b1_style2 train
  python -m bench.b1_style2 eval
  python -m bench.b1_style2 train --n-writers 200 --seed 1 --steps 4000 --ckpt ...   # writer curve
  python -m bench.b1_style2 ncurve --ckpts ...
"""
import argparse
import json
import pickle
import random

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from .b1_cross import TEST
from .b1_score import GlyphNet, glyph, load_all, ranks, score_all, shift
from .b1_style import CACHE, V1


class SetEncoder(nn.Module):
    def __init__(self, d=384, out=256, layers=2):
        super().__init__()
        def block(i, o):
            return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(),
                                 nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(), nn.MaxPool2d(2))
        self.cnn = nn.Sequential(block(1, 32), block(32, 64), block(64, 128), block(128, 256), nn.Flatten(),
                                 nn.Dropout(0.1), nn.Linear(256 * 16, d))
        self.cls = nn.ParameterDict({s: nn.Parameter(torch.randn(1, 1, d) * 0.02) for s in ("zh", "en")})
        self.script = nn.ParameterDict({s: nn.Parameter(torch.zeros(1, 1, d)) for s in ("zh", "en")})
        layer = nn.TransformerEncoderLayer(d, 6, 4 * d, dropout=0.1, batch_first=True, norm_first=True)
        self.pool = nn.TransformerEncoder(layer, layers)
        self.head = nn.ModuleDict({s: nn.Sequential(nn.LayerNorm(d), nn.Linear(d, out)) for s in ("zh", "en")})
        self.log_t = nn.Parameter(torch.tensor(np.log(0.07), dtype=torch.float32))

    def forward(self, imgs, script):
        """imgs (B, K, 64, 64) uint8 -> (B, out) unit vectors."""
        B, K = imgs.shape[:2]
        x = 1.0 - imgs.float().view(B * K, 1, 64, 64) / 255.0
        tok = self.cnn(x).view(B, K, -1) + self.script[script]
        h = self.pool(torch.cat([self.cls[script].expand(B, -1, -1), tok], 1))
        return F.normalize(self.head[script](h[:, 0]), dim=1)


def info_nce(a, b, t):
    logits = a @ b.T / t
    y = torch.arange(len(a), device=a.device)
    return (F.cross_entropy(logits, y) + F.cross_entropy(logits.T, y)) / 2


def splits(C):
    """Same 735/81 split as bench/b1_style.train."""
    test_set = set(json.load(open(V1))["sdt_en_test_split"])
    train_w = sorted(w for w, s in C["split"].items() if s == "train")
    random.Random(0).shuffle(train_w)
    n_val = len(train_w) // 10
    val_w, tr_w = sorted(train_w[:n_val]), sorted(train_w[n_val:])
    assert not test_set & set(train_w)
    return tr_w, val_w


def non_test(C, w):
    return [i for i, c in enumerate(C["en_labels"][w]) if c not in TEST]


def train(args):
    C = pickle.load(open(CACHE, "rb"))
    tr_w, val_w = splits(C)
    if args.n_writers and args.n_writers < len(tr_w):
        tr_w = sorted(random.Random(args.seed).sample(tr_w, args.n_writers))
    torch.manual_seed(args.seed)
    print(f"{len(tr_w)} training writers, {len(val_w)} validation writers, seed {args.seed}")
    nt = {w: np.array(non_test(C, w)) for w in C["en"]}
    dev = "cuda"
    model = SetEncoder().to(dev)
    print(f"{sum(p.numel() for p in model.parameters()) / 1e6:.1f}M parameters")
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.05)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, args.lr, total_steps=args.steps, pct_start=0.05)
    rng = np.random.default_rng(args.seed)
    T = lambda x: torch.tensor(x, device=dev)

    def views(ws, kz, ke, aug):
        zh1, zh2, en1, en2 = [], [], [], []
        for w in ws:
            iz = rng.choice(len(C["zh"][w]), 2 * kz, replace=False)
            ie = rng.choice(nt[w], 2 * ke, replace=len(nt[w]) < 2 * ke)
            zh1.append(C["zh"][w][iz[:kz]]); zh2.append(C["zh"][w][iz[kz:]])
            en1.append(C["en"][w][ie[:ke]]); en2.append(C["en"][w][ie[ke:]])
        out = []
        for v in (zh1, zh2, en1, en2):
            v = np.stack(v)
            if aug:
                v = shift(v.reshape(-1, 64, 64), rng).reshape(v.shape)
            out.append(T(v))
        return out

    @torch.no_grad()
    def evaluate(reps=4):
        model.eval()
        out = {}
        for kz in (15, 50):
            r = []
            for _ in range(reps):
                zh, _, en, _ = views(val_w, kz, 15, False)
                r.append(ranks(model(zh, "zh") @ model(en, "en").T)[0].mean().item())
            out[f"zh{kz}_rank"] = float(np.mean(r))
        model.train()
        return out

    best, hist = 1.0, []
    for step in range(1, args.steps + 1):
        kz, ke = int(rng.integers(10, 61)), int(rng.integers(5, 21))
        ws = list(rng.choice(tr_w, args.batch, replace=False))
        zh1, zh2, en1, en2 = views(ws, kz, ke, True)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            z1, z2, e1, e2 = model(zh1, "zh"), model(zh2, "zh"), model(en1, "en"), model(en2, "en")
        z1, z2, e1, e2 = z1.float(), z2.float(), e1.float(), e2.float()
        t = model.log_t.exp().clamp(0.02, 0.5)
        loss = (info_nce(z1, e1, t) + info_nce(z2, e2, t)) / 2 + args.w_same * (info_nce(z1, z2, t) + info_nce(e1, e2, t))
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        if step % args.eval_every == 0:
            v = evaluate()
            hist.append({"step": step, "loss": float(loss), "t": float(t), **v})
            print(f"step {step} loss {loss.item():.3f} t {t.item():.3f} val " +
                  " ".join(f"{a} {b:.3f}" for a, b in v.items()), flush=True)
            if v["zh50_rank"] < best:
                best = v["zh50_rank"]
                torch.save({"model": model.state_dict(), "step": step, "val": v,
                            "n_writers": len(tr_w), "seed": args.seed}, args.ckpt)
    json.dump(hist, open(args.ckpt + ".hist.json", "w"), indent=1)
    print("best val zh50 rank", best, "->", args.ckpt)


@torch.no_grad()
def evaluate_b1(args):
    dev = "cuda"
    C, G, v1, latin = load_all(dev)
    zh_refs, en_refs = v1["zh_refs"], v1["en_refs"]
    test_w = sorted(v1["sdt_en_test_split"])
    donors = sorted(w for w, s in C["split"].items() if s == "train" and all(c in latin.get(w, {}) for c in TEST)
                    and all(c in C["zh_labels"][w] for c in zh_refs) and all(c in C["en_labels"][w] for c in en_refs))
    T = lambda x: torch.tensor(np.asarray(x), device=dev)
    ck = torch.load(args.ckpt, map_location=dev, weights_only=False)
    enc = SetEncoder().to(dev)
    enc.load_state_dict(ck["model"])
    enc.eval()
    sk = torch.load(args.scorer, map_location=dev, weights_only=False)
    scorer = GlyphNet().to(dev)
    scorer.load_state_dict(sk["model"])
    scorer.eval()
    print(f"encoder step {ck['step']} val {ck['val']}; {len(test_w)} test writers, {len(donors)} donors")
    one = lambda arr, script: enc(T(arr[None]), script)[0]
    d_en = torch.stack([one(C["en"][w][non_test(C, w)], "en") for w in donors])
    truth15 = torch.stack([one(C["en"][w][non_test(C, w)[:15]], "en") for w in test_w])
    res = {"encoder_step": ck["step"], "encoder_val": ck["val"], "points": []}
    for side, grid in (("zh", (1, 3, 5, 10, 15, 30, 50, 100, 200, 415)), ("en", (1, 3, 5, 10, 15, 30, 40))):
        for n in grid:
            full = n == (415 if side == "zh" else 40)
            seeds = [0] if full else list(range(args.seeds))
            items, emb_r = {}, []
            for sd in seeds:
                rng = np.random.default_rng(1000 * sd + n)
                qs = []
                for w in test_w:
                    pool = np.arange(len(C["zh_labels"][w])) if side == "zh" else np.array(non_test(C, w))
                    qs.append(one(C[side][w][rng.choice(pool, n, replace=False)], side))
                q = torch.stack(qs)
                if side == "zh":
                    emb_r.append(float(ranks(q @ truth15.T)[0].mean()))
                top = torch.argmax(q @ d_en.T, 1).cpu().numpy()
                cand = {f"{side}_n{n}_s{sd}": {(w, c): glyph(G, donors[top[i]], c)
                                                for i, w in enumerate(test_w) for c in TEST}}
                score_all(cand, test_w, G, scorer, dev, use_chamfer=False, items=items)
            per = np.mean([v for (m, l), v in items.items() if l == "learned_writer"], 0)
            bs = np.random.default_rng(0)
            b = [per[bs.integers(0, len(per), len(per))].mean() for _ in range(2000)]
            pt = {"side": side, "n": n, "seeds": len(seeds),
                  "embedding_rank": float(np.mean(emb_r)) if emb_r else None,
                  "learned_writer": {"own_rank": float(per.mean()),
                                     "ci95": [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))]},
                  "per_writer": per.tolist()}
            res["points"].append(pt)
            print(f"== {side} n={n}: embedding {pt['embedding_rank']} writer {per.mean():.3f} "
                  f"[{pt['learned_writer']['ci95'][0]:.3f}, {pt['learned_writer']['ci95'][1]:.3f}]", flush=True)
            json.dump(res, open(args.out, "w"), indent=1)
    print("wrote", args.out)


@torch.no_grad()
def cues(args):
    """zh -> en retrieval among the 137 test writers before and after removing stroke width and
    size/position (as `b1_score cues` for v2), for 15 and 100 Chinese characters."""
    from .b1_score import normalise_ink, refit
    dev = "cuda"
    C = pickle.load(open(CACHE, "rb"))
    test_w = sorted(json.load(open(V1))["sdt_en_test_split"])
    ck = torch.load(args.ckpt, map_location=dev, weights_only=False)
    enc = SetEncoder().to(dev)
    enc.load_state_dict(ck["model"])
    enc.eval()
    T = lambda x: torch.tensor(np.asarray(x), device=dev)
    rng = np.random.default_rng(0)
    out = {"encoder_step": ck["step"]}
    for n in (15, 100):
        zh = {w: C["zh"][w][rng.choice(len(C["zh"][w]), n, replace=False)] for w in test_w}
        en = {w: C["en"][w][non_test(C, w)[:15]] for w in test_w}
        for name, f in {"as_is": lambda x: x, "one_stroke_width": normalise_ink, "refit_box": refit,
                        "both": lambda x: refit(normalise_ink(x))}.items():
            qz = torch.stack([enc(T(f(zh[w])[None]), "zh")[0] for w in test_w])
            qe = torch.stack([enc(T(f(en[w])[None]), "en")[0] for w in test_w])
            r, t = ranks(qz @ qe.T)
            out[f"zh{n}_{name}"] = {"rank": float(r.mean()), "top1": float(t.float().mean())}
            print(f"zh{n} {name}", out[f"zh{n}_{name}"], flush=True)
    json.dump(out, open(args.out[:-5] + "_cues.json", "w"), indent=1)


@torch.no_grad()
def hub(args):
    """Is cross-script donor choice hurt by hubness? For v2 and v6: how many distinct donors the
    137 Chinese queries pick, and borrowing scores with raw cosine vs. each script's embeddings
    centred on the donors' (training writers') mean, vs. CSLS (k = 10)."""
    from .b1_style import Encoder
    dev = "cuda"
    C, G, v1, latin = load_all(dev)
    zh_refs, en_refs = v1["zh_refs"], v1["en_refs"]
    test_w = sorted(v1["sdt_en_test_split"])
    donors = sorted(w for w, s in C["split"].items() if s == "train" and all(c in latin.get(w, {}) for c in TEST)
                    and all(c in C["zh_labels"][w] for c in zh_refs) and all(c in C["en_labels"][w] for c in en_refs))
    T = lambda x: torch.tensor(np.asarray(x), device=dev)
    sk = torch.load(args.scorer, map_location=dev, weights_only=False)
    scorer = GlyphNet().to(dev)
    scorer.load_state_dict(sk["model"])
    scorer.eval()
    models = {}
    e2 = Encoder().to(dev)
    e2.load_state_dict(torch.load("runs/bench/b1_style.pt", map_location=dev, weights_only=False)["model"])
    models["v2"] = e2.eval()
    e6 = SetEncoder().to(dev)
    e6.load_state_dict(torch.load(args.ckpt, map_location=dev, weights_only=False)["model"])
    models["v6"] = e6.eval()
    res, per_writer = {}, {}
    for name, enc in models.items():
        one = lambda arr, script: enc(T(arr[None]), script)[0]
        d_en = torch.stack([one(C["en"][w][non_test(C, w)], "en") for w in donors])
        rng = np.random.default_rng(7)
        d_zh = torch.stack([one(C["zh"][w][rng.choice(len(C["zh"][w]), 50, replace=False)], "zh") for w in donors])
        mu_zh, mu_en = d_zh.mean(0), d_en.mean(0)
        gap = float((F.normalize(mu_zh, dim=0) @ F.normalize(mu_en, dim=0)))
        own = float((d_zh * d_en).sum(1).mean())
        print(f"{name}: mean own zh.en cosine {own:.3f}; |mean zh| {mu_zh.norm():.3f} |mean en| {mu_en.norm():.3f} "
              f"cos(mean zh, mean en) {gap:.3f}", flush=True)
        dc_en = F.normalize(d_en - mu_en, dim=1)
        r_en = (d_en @ d_zh.T).topk(10, dim=1).values.mean(1)       # CSLS penalty per donor
        for n in (15, 50, 415):
            seeds = [0] if n == 415 else list(range(args.seeds))
            per = {how: [] for how in ("raw", "centred", "csls")}
            stats = {how: [] for how in per}
            for sd in seeds:
                rng = np.random.default_rng(1000 * sd + n)
                q = torch.stack([one(C["zh"][w][rng.choice(len(C["zh"][w]), n, replace=False)], "zh") for w in test_w])
                qc = F.normalize(q - mu_zh, dim=1)
                r_q = (q @ d_en.T).topk(10, dim=1).values.mean(1, keepdim=True)
                choices = {"raw": q @ d_en.T, "centred": qc @ dc_en.T, "csls": 2 * q @ d_en.T - r_q - r_en[None]}
                for how, S in choices.items():
                    top = torch.argmax(S, 1).cpu().numpy()
                    cnt = np.bincount(top, minlength=len(donors))
                    items = {}
                    cand = {"x": {(w, c): glyph(G, donors[top[i]], c) for i, w in enumerate(test_w) for c in TEST}}
                    score_all(cand, test_w, G, scorer, dev, use_chamfer=False, items=items)
                    per[how].append(items[("x", "learned_writer")])
                    stats[how].append(((cnt > 0).sum(), cnt.max()))
            for how in per:
                pw = np.mean(per[how], 0)
                key = f"{name}_zh{n}_{how}"
                per_writer[key] = pw
                res[key] = {"writer_rank": float(pw.mean()), "draws": len(seeds),
                            "distinct_donors": float(np.mean([a for a, _ in stats[how]])),
                            "max_picks": float(np.mean([b for _, b in stats[how]]))}
                print(key, res[key], flush=True)
    bs = np.random.default_rng(0)
    res["_paired"] = {}
    for n in (15, 50, 415):
        for a, b in ((f"v6_zh{n}_centred", f"v2_zh{n}_raw"), (f"v6_zh{n}_centred", f"v6_zh{n}_raw"),
                     (f"v2_zh{n}_centred", f"v2_zh{n}_raw"), (f"v6_zh{n}_csls", f"v2_zh{n}_raw")):
            d = per_writer[a] - per_writer[b]
            bb = [d[bs.integers(0, len(d), len(d))].mean() for _ in range(5000)]
            res["_paired"][f"{a} - {b}"] = {"diff": float(d.mean()),
                                            "ci95": [float(np.percentile(bb, 2.5)), float(np.percentile(bb, 97.5))]}
            print(f"{a} - {b}: {d.mean():+.3f} [{np.percentile(bb, 2.5):+.3f}, {np.percentile(bb, 97.5):+.3f}]")
    json.dump(res, open(args.out[:-5] + "_hub.json", "w"), indent=1)


@torch.no_grad()
def ncurve(args):
    """Training-writer curve: for each checkpoint (trained on a subset of the 735 writers),
    zh15 -> en15 retrieval among the 137 test writers, and centred borrowing (as in `hub`) from
    15 and 50 Chinese characters, scored by the v4 scorer at writer level."""
    dev = "cuda"
    C, G, v1, latin = load_all(dev)
    zh_refs, en_refs = v1["zh_refs"], v1["en_refs"]
    test_w = sorted(v1["sdt_en_test_split"])
    donors = sorted(w for w, s in C["split"].items() if s == "train" and all(c in latin.get(w, {}) for c in TEST)
                    and all(c in C["zh_labels"][w] for c in zh_refs) and all(c in C["en_labels"][w] for c in en_refs))
    T = lambda x: torch.tensor(np.asarray(x), device=dev)
    sk = torch.load(args.scorer, map_location=dev, weights_only=False)
    scorer = GlyphNet().to(dev)
    scorer.load_state_dict(sk["model"])
    scorer.eval()
    truth_en = {w: C["en"][w][non_test(C, w)[:15]] for w in test_w}
    res, per_writer = {"runs": []}, {}
    for path in args.ckpts:
        ck = torch.load(path, map_location=dev, weights_only=False)
        enc = SetEncoder().to(dev)
        enc.load_state_dict(ck["model"])
        enc.eval()
        one = lambda arr, script: enc(T(arr[None]), script)[0]
        d_en = torch.stack([one(C["en"][w][non_test(C, w)], "en") for w in donors])
        rng = np.random.default_rng(7)
        d_zh = torch.stack([one(C["zh"][w][rng.choice(len(C["zh"][w]), 50, replace=False)], "zh") for w in donors])
        mu_zh, mu_en = d_zh.mean(0), d_en.mean(0)
        dc_en = F.normalize(d_en - mu_en, dim=1)
        te = torch.stack([one(truth_en[w], "en") for w in test_w])
        run = {"ckpt": path, "n_writers": ck.get("n_writers", 735), "seed": ck.get("seed", 0),
               "step": ck["step"], "val": ck["val"]}
        for n in (15, 50):
            emb, pw = [], []
            for sd in range(args.seeds):
                rng = np.random.default_rng(1000 * sd + n)
                q = torch.stack([one(C["zh"][w][rng.choice(len(C["zh"][w]), n, replace=False)], "zh") for w in test_w])
                emb.append(float(ranks(q @ te.T)[0].mean()))
                for how, S in (("raw", q @ d_en.T), ("centred", F.normalize(q - mu_zh, dim=1) @ dc_en.T)):
                    top = torch.argmax(S, 1).cpu().numpy()
                    items = {}
                    cand = {"x": {(w, c): glyph(G, donors[top[i]], c) for i, w in enumerate(test_w) for c in TEST}}
                    score_all(cand, test_w, G, scorer, dev, use_chamfer=False, items=items)
                    pw.append((how, items[("x", "learned_writer")]))
            run[f"zh{n}_test_retrieval"] = float(np.mean(emb))
            for how in ("raw", "centred"):
                v = np.mean([x for h, x in pw if h == how], 0)
                run[f"zh{n}_borrow_{how}"] = float(v.mean())
                per_writer[(path, n, how)] = v
        res["runs"].append(run)
        print(json.dumps(run), flush=True)
        json.dump(res, open(args.out, "w"), indent=1)
    # mean over seeds per size, and paired difference of each size vs. the largest
    sizes = sorted({r["n_writers"] for r in res["runs"]})
    bs = np.random.default_rng(0)
    res["by_size"] = {}
    for n in (15, 50):
        for how in ("raw", "centred"):
            pw = {s: np.mean([per_writer[(r["ckpt"], n, how)] for r in res["runs"] if r["n_writers"] == s], 0)
                  for s in sizes}
            for s in sizes:
                rs = [r for r in res["runs"] if r["n_writers"] == s]
                e = res["by_size"].setdefault(str(s), {"runs": len(rs)})
                e[f"zh{n}_test_retrieval"] = float(np.mean([r[f"zh{n}_test_retrieval"] for r in rs]))
                e[f"zh{n}_borrow_{how}"] = float(pw[s].mean())
                d = pw[s] - pw[sizes[-1]]
                bb = [d[bs.integers(0, len(d), len(d))].mean() for _ in range(5000)]
                e[f"zh{n}_borrow_{how}_minus_{sizes[-1]}"] = {
                    "diff": float(d.mean()), "ci95": [float(np.percentile(bb, 2.5)), float(np.percentile(bb, 97.5))]}
    for s, e in res["by_size"].items():
        print(s, json.dumps(e))
    json.dump(res, open(args.out, "w"), indent=1)
    print("wrote", args.out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["train", "eval", "cues", "hub", "ncurve"])
    ap.add_argument("--ckpt", default="runs/bench/b1_style2.pt")
    ap.add_argument("--scorer", default="runs/bench/b1_scorer.pt")
    ap.add_argument("--steps", type=int, default=15000)
    ap.add_argument("--batch", type=int, default=48)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--w-same", type=float, default=0.25)
    ap.add_argument("--eval-every", type=int, default=500)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--out", default="runs/bench/b1_v6.json")
    ap.add_argument("--n-writers", type=int, default=0, help="train on a random subset of this many writers")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--ckpts", nargs="*", default=[])
    args = ap.parse_args()
    {"train": train, "eval": evaluate_b1, "cues": cues, "hub": hub, "ncurve": ncurve}[args.cmd](args)


if __name__ == "__main__":
    main()
