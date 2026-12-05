"""P10: a writer-identification model to check that no preset is a real person.

The B1 embedding, applied to glyphs rendered from strokes, identifies only 46% of real writers
from 30 Chinese characters (it was trained on SDT's dataset images). This one is trained on
exactly what is checked: CASIA-OLHWDB1.x isolated characters of all 1020 writers, rendered with
bench.b1_cross.render, the B1 v6 set encoder (bench/b1_style2.SetEncoder), InfoNCE between two
sets of the same writer.
Characters are split: training never sees the 63 check characters (p10.sample.CHARS), so a
writer is recognised from characters the model never saw for anyone.

  train: sets of 10-30 training characters per writer, two views per writer, batch of writers
  eval:  gallery A_w = 60 training characters; probe B_w = 30 check characters (unseen) ->
         top-1 identification; stand-out ratio = d(probe, own) / d(probe, nearest other)
  presets and copies (data/p10/preset_glyphs.pkl): their 30 check characters as a probe ->
         nearest writer, stand-out ratio d1 / d2, and whether that ratio looks like a real
         identification (compared with the real probes')

  python -m p10.writer_id train      # GPU -> runs/p10/writer_id.pt
  python -m p10.writer_id check      # -> runs/p10/writer_id_check.json
"""
import argparse
import json
import pickle

import numpy as np
import torch
import torch.nn.functional as F

CACHE = "data/p10/writer_id_cache.npz"
N_TRAIN_CH = 240


def build_cache():
    from bench.b1_cross import render
    from p10.sample import CHARS
    D = pickle.load(open("data/casia_pot/chars.pkl", "rb"))["chars"]
    check = set(CHARS)
    rng = np.random.default_rng(0)
    ws, tr, te = [], [], []
    for w, v in D.items():
        zh = [(c, s) for c, s in v if "一" <= c <= "鿿" and s]
        a = [s for c, s in zh if c not in check]
        b = [s for c, s in zh if c in check]
        if len(a) < N_TRAIN_CH or len(b) < 40:
            continue
        idx = rng.choice(len(a), N_TRAIN_CH, replace=False)
        ws.append(w)
        tr.append(np.stack([render(a[i]) for i in idx]))
        te.append(np.stack([render(s) for s in b[:40]]))
    np.savez(CACHE, writers=np.array(ws), train=np.stack(tr), test=np.stack(te))
    print(len(ws), "writers cached", flush=True)


def train(a):
    from bench.b1_style2 import SetEncoder
    import os
    if not os.path.exists(CACHE):
        build_cache()
    Z = np.load(CACHE)
    X = torch.tensor(Z["train"])                       # (W, 240, 64, 64) uint8
    W = len(X)
    dev = "cuda"
    torch.manual_seed(0)
    model = SetEncoder().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-4, weight_decay=0.05)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 3e-4, total_steps=a.steps, pct_start=0.05)
    rng = np.random.default_rng(0)
    for step in range(1, a.steps + 1):
        model.train()
        ws = rng.choice(W, a.batch, replace=False)
        k = int(rng.integers(10, 31))
        v1, v2 = [], []
        for w in ws:
            p = rng.permutation(N_TRAIN_CH)
            v1.append(X[w, p[:k]])
            v2.append(X[w, p[k:2 * k]])
        e1 = model(torch.stack(v1).to(dev), "zh")
        e2 = model(torch.stack(v2).to(dev), "zh")
        t = model.log_t.exp()
        logits = e1 @ e2.T / t
        y = torch.arange(len(ws), device=dev)
        loss = (F.cross_entropy(logits, y) + F.cross_entropy(logits.T, y)) / 2
        opt.zero_grad()
        loss.backward()
        opt.step()
        sched.step()
        if step % 500 == 0:
            acc = evaluate(model, Z, dev)["top1"]
            print(f"step {step} loss {float(loss):.3f} top-1 on unseen characters {acc:.3f}", flush=True)
    torch.save({"model": model.state_dict()}, a.ckpt)


@torch.no_grad()
def embed(model, sets, dev):
    model.eval()
    x = torch.tensor(np.asarray(sets))
    return torch.cat([model(x[i:i + 64].to(dev), "zh") for i in range(0, len(x), 64)]).cpu().numpy()


@torch.no_grad()
def evaluate(model, Z, dev, rng=None):
    rng = rng or np.random.default_rng(1)
    tr, te = Z["train"], Z["test"]
    A = embed(model, np.stack([tr[w, rng.choice(N_TRAIN_CH, 60, replace=False)] for w in range(len(tr))]), dev)
    B = embed(model, np.stack([te[w, rng.choice(40, 30, replace=False)] for w in range(len(te))]), dev)
    S = 1 - B @ A.T
    own = np.diag(S).copy()
    top1 = float((S.argmin(1) == np.arange(len(S))).mean())
    S2 = S.copy()
    np.fill_diagonal(S2, np.inf)
    return {"top1": top1, "A": A, "standout": own / S2.min(1), "own": own}


def check(a):
    from bench.b1_cross import render
    from bench.b1_style2 import SetEncoder
    from p10.sample import CHARS
    dev = "cuda"
    Z = np.load(CACHE)
    model = SetEncoder().to(dev)
    model.load_state_dict(torch.load(a.ckpt, map_location=dev)["model"])
    ev = evaluate(model, Z, dev)
    A, so = ev["A"], ev["standout"]
    ws = [int(w) for w in Z["writers"]]
    print(f"real writers {len(ws)}: top-1 from 30 unseen characters {ev['top1']:.3f}; stand-out ratio of the true "
          f"writer: median {np.median(so):.2f}, 90% below {np.percentile(so, 90):.2f}", flush=True)
    G = pickle.load(open(a.glyphs, "rb"))
    rng = np.random.default_rng(2)
    res = {"real_top1": ev["top1"], "real_standout_median": float(np.median(so)),
           "real_standout_p90": float(np.percentile(so, 90)), "n_writers": len(ws), "presets": {}}
    for name, g in G.items():
        imgs = [render(s) for c, s in g["zh"] if c in CHARS]
        if len(imgs) < 30:
            continue
        sets = np.stack([np.stack([imgs[i] for i in rng.choice(len(imgs), 30, replace=False)]) for _ in range(6)])
        P = embed(model, sets, dev).mean(0)
        P /= np.linalg.norm(P)
        d = 1 - A @ P
        o = np.argsort(d)
        ratio = float(d[o[0]] / d[o[1]])
        src = [ws.index(w) for w in g["writers"] if w in ws]
        r = {"nearest_writer": ws[o[0]], "standout": ratio,
             "share_real_more_distinct": float((so < ratio).mean()),     # real identifications sharper than this
             "source_ranks": [int(np.where(o == s)[0][0]) for s in src]}
        res["presets"][name] = r
        print(f"{name:12s} nearest {ws[o[0]]:5d} stand-out {ratio:.2f} ({100 * r['share_real_more_distinct']:.0f}% of real "
              f"identifications are sharper); source ranks {r['source_ranks']}", flush=True)
    json.dump(res, open("runs/p10/writer_id_check.json", "w"), indent=1)


def gallery(a):
    """the real-writer side of the check, saved so the preset search (p10.search) can
    score candidates without the CASIA cache"""
    from bench.b1_style2 import SetEncoder
    dev = "cuda"
    Z = np.load(CACHE)
    model = SetEncoder().to(dev)
    model.load_state_dict(torch.load(a.ckpt, map_location=dev)["model"])
    ev = evaluate(model, Z, dev)
    np.savez("runs/p10/writer_id_gallery.npz", A=ev["A"], writers=Z["writers"], standout=ev["standout"])
    print("gallery", ev["A"].shape, "top-1", ev["top1"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["train", "check", "gallery"])
    ap.add_argument("--steps", type=int, default=6000)
    ap.add_argument("--batch", type=int, default=96)
    ap.add_argument("--ckpt", default="runs/p10/writer_id.pt")
    ap.add_argument("--glyphs", default="data/p10/preset_glyphs.pkl")
    a = ap.parse_args()
    {"train": train, "check": check, "gallery": gallery}[a.cmd](a)


if __name__ == "__main__":
    main()
