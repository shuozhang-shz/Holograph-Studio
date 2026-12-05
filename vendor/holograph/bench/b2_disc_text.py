"""B2 step 2, on natural text: "same person?" discriminator whose Chinese and digits come from the
same writer's pages (written in one sitting), and whether matching global style fools it.

Characters come from the recogniser-guided alignment (bench.b2_text align), reliable ones only
(bench.b2_consistency.reliable). Glyphs are rendered at one fixed scale (pen units -> pixels), so
size, aspect and slant stay visible. Train writers: WPTT *-Train files; test: *-Test files.

Model and test conditions as bench.b2_disc (siamese SetEncoder, InfoNCE; AUC of own digits against
random / matched / oracle / own_matched). Matching moves each digit of writer B by the writer-level
difference in (log height, log aspect, slant) between B's digits and the target:
  matched  target = A's digit means predicted from A's Chinese (linear map fitted on train writers)
  oracle   target = A's real digit means

  python -m bench.b2_disc_text build
  python -m bench.b2_disc_text train
  python -m bench.b2_disc_text test
"""
import argparse
import json
import pickle

import numpy as np
import torch

from .b2_consistency import reliable
from .b2_disc import SIZE, auc, render_fixed, transform

PAGES = "data/casia_text/pages.pkl"
CHARS = "data/casia_text/chars_aligned.pkl"
DATA = "data/casia_text/disc_text.pkl"
CACHE = "data/casia_text/disc_text_cache.npz"
CKPT = "runs/b2/disc_text.pt"
N_ZH, N_DG = 300, 40


def stats(strokes):
    P = np.concatenate(strokes)
    h = max(np.ptp(P[:, 1]), 1e-3)
    w = max(np.ptp(P[:, 0]), 1e-3)
    from .b2_text import char_features
    s = char_features(strokes)["slant"]
    return np.array([np.log(h), np.log(w / h), s if np.isfinite(s) else 0.0])


def build(args):
    pages = {(p["writer"], p["page"]): p for p in pickle.load(open(PAGES, "rb"))}
    rows = pickle.load(open(CHARS, "rb"))
    data = {}
    for r in rows:
        if r["kind"] not in ("cjk", "digit") or not reliable(r):
            continue
        p = pages[(r["writer"], r["page"])]
        ln = p["lines"][r["line"]]
        a, b = r["strokes"]
        st = [p["strokes"][t] for t in ln["strokes"][a:b]]
        if not st or sum(len(s) for s in st) < 2:
            continue
        d = data.setdefault(r["writer"], {"zh": [], "dg": [], "dg_ch": [], "split": r["split"]})
        if r["kind"] == "cjk":
            d["zh"].append(st)
        else:
            d["dg"].append(st)
            d["dg_ch"].append(r["ch"])
    rng = np.random.default_rng(0)
    out = {}
    for w, d in data.items():
        if len(d["dg"]) < 12 or len(d["zh"]) < 100:
            continue
        iz = rng.choice(len(d["zh"]), min(N_ZH, len(d["zh"])), replace=False)
        idg = rng.choice(len(d["dg"]), min(N_DG, len(d["dg"])), replace=False)
        out[w] = {"zh": [d["zh"][i] for i in iz], "dg": [d["dg"][i] for i in idg],
                  "dg_ch": [d["dg_ch"][i] for i in idg], "split": "test" if "Test" in d["split"] else "train"}
    hs = [np.ptp(np.concatenate(s)[:, 1]) for w in list(out)[:300] for s in out[w]["zh"][:20]]
    px = (SIZE * 0.45) / float(np.median(hs))
    pickle.dump({"data": out, "px": px}, open(DATA, "wb"))
    n_tr = sum(v["split"] == "train" for v in out.values())
    print(f"{len(out)} writers ({n_tr} train, {len(out) - n_tr} test), px/unit {px:.3f} -> {DATA}")
    ws = sorted(out)
    zh = np.full((len(ws), N_ZH, SIZE, SIZE), 255, np.uint8)
    dg = np.full((len(ws), N_DG, SIZE, SIZE), 255, np.uint8)
    nz = np.zeros(len(ws), int)
    nd = np.zeros(len(ws), int)
    for a, w in enumerate(ws):
        for i, s in enumerate(out[w]["zh"]):
            zh[a, i] = render_fixed(s, px)
        for i, s in enumerate(out[w]["dg"]):
            dg[a, i] = render_fixed(s, px)
        nz[a], nd[a] = len(out[w]["zh"]), len(out[w]["dg"])
    np.savez(CACHE, writers=np.array(ws), zh=zh, dg=dg, nz=nz, nd=nd,
             split=np.array([out[w]["split"] for w in ws]))
    print("cached", CACHE)


def train(args):
    from .b1_score import shift
    from .b1_style2 import SetEncoder, info_nce
    C = np.load(CACHE)
    tr = np.flatnonzero(C["split"] == "train")
    ZH, DG, nz, nd = C["zh"], C["dg"], C["nz"], C["nd"]
    print(f"{len(tr)} train writers", flush=True)
    rng = np.random.default_rng(0)
    dev = "cuda"
    torch.manual_seed(0)
    model = SetEncoder().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.05)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, args.lr, total_steps=args.steps, pct_start=0.05)
    for step in range(1, args.steps + 1):
        b = rng.choice(tr, args.batch, replace=False)
        zh = np.stack([ZH[i][rng.choice(nz[i], args.k, replace=False)] for i in b])
        dg = np.stack([DG[i][rng.choice(nd[i], 10, replace=False)] for i in b])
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
            print(f"step {step} loss {loss.item():.3f} batch top-1 {acc:.3f} (chance {1 / len(b):.3f})", flush=True)
    torch.save({"model": model.state_dict(), "k": args.k}, args.ckpt)
    print("saved", args.ckpt)


@torch.no_grad()
def test(args):
    from .b1_style2 import SetEncoder
    D = pickle.load(open(DATA, "rb"))
    data, px = D["data"], D["px"]
    ck = torch.load(args.ckpt, map_location="cuda", weights_only=False)
    K = ck["k"]
    enc = SetEncoder().cuda()
    enc.load_state_dict(ck["model"])
    enc.eval()
    tr = sorted(w for w in data if data[w]["split"] == "train")
    te = sorted(w for w in data if data[w]["split"] == "test")
    # writer-level means of (log h, log aspect, slant); digits per class-centred so that the mix of
    # digit classes a writer happened to write does not matter
    allc = {}
    for w in tr + te:
        for ch, s in zip(data[w]["dg_ch"], data[w]["dg"]):
            allc.setdefault(ch, []).append(stats(s))
    cmean = {c: np.mean(v, 0) for c, v in allc.items()}
    st = {}
    for w in tr + te:
        zh = np.mean([stats(s) for s in data[w]["zh"][:150]], 0)
        dg = np.mean([stats(s) - cmean[c] for c, s in zip(data[w]["dg_ch"], data[w]["dg"])], 0)
        st[w] = (zh, dg)
    X = np.stack([np.append(st[w][0], 1.0) for w in tr])
    Y = np.stack([st[w][1] for w in tr])
    coef = np.linalg.lstsq(X, Y, rcond=None)[0]
    pred = {w: np.append(st[w][0], 1.0) @ coef for w in te}
    r = {n: float(np.corrcoef([st[w][1][j] for w in te], [pred[w][j] for w in te])[0, 1])
         for j, n in enumerate(["log_h", "log_aspect", "slant"])}
    print("digit writer means predicted from Chinese, test writers, r:", r, flush=True)
    rng = np.random.default_rng(1)

    def moved(w, delta, idx):
        return [transform(data[w]["dg"][i], stats(data[w]["dg"][i]), stats(data[w]["dg"][i]) + delta) for i in idx]

    cond = {k: [] for k in ("own", "random", "matched", "oracle", "own_matched")}
    for a, w in enumerate(te):
        b = te[(a + 1 + rng.integers(0, len(te) - 1)) % len(te)]
        sets = {k: [] for k in cond}
        zhs = []
        for rep in range(args.reps):
            iz = rng.choice(len(data[w]["zh"]), K, replace=False)
            zhs.append(np.stack([render_fixed(data[w]["zh"][i], px) for i in iz]))
            ia = rng.choice(len(data[w]["dg"]), 10, replace=False)
            ib = rng.choice(len(data[b]["dg"]), 10, replace=False)
            dgs = {"own": [data[w]["dg"][i] for i in ia], "random": [data[b]["dg"][i] for i in ib],
                   "matched": moved(b, pred[w] - st[b][1], ib), "oracle": moved(b, st[w][1] - st[b][1], ib),
                   "own_matched": moved(w, pred[w] - st[w][1], ia)}
            for k, v in dgs.items():
                sets[k].append(np.stack([render_fixed(s, px) for s in v]))
        z = enc(torch.tensor(np.stack(zhs)).cuda(), "zh")
        for k in cond:
            d = enc(torch.tensor(np.stack(sets[k])).cuda(), "en")
            cond[k].append(float((z * d).sum(1).mean()))
    res = {"n_test_writers": len(te), "predict_r": r, "auc_vs_own": {}, "paired": {}}
    s = {k: np.array(v) for k, v in cond.items()}
    bs = np.random.default_rng(0)
    n = len(te)
    for k in ("random", "matched", "oracle", "own_matched"):
        boots = [auc(s["own"][i], s[k][i]) for i in (bs.integers(0, n, n) for _ in range(1000))]
        res["auc_vs_own"][k] = {"auc": auc(s["own"], s[k]),
                                "ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]}
        print(f"AUC own vs {k:12s} {res['auc_vs_own'][k]['auc']:.3f} "
              f"[{res['auc_vs_own'][k]['ci95'][0]:.3f}, {res['auc_vs_own'][k]['ci95'][1]:.3f}]", flush=True)
    for a, b in (("matched", "random"), ("oracle", "random")):
        dd = [auc(s["own"][i], s[a][i]) - auc(s["own"][i], s[b][i]) for i in (bs.integers(0, n, n) for _ in range(1000))]
        res["paired"][f"{a}-{b}"] = {"diff": auc(s["own"], s[a]) - auc(s["own"], s[b]),
                                     "ci95": [float(np.percentile(dd, 2.5)), float(np.percentile(dd, 97.5))]}
        print(f"AUC({a}) - AUC({b}) = {res['paired'][f'{a}-{b}']['diff']:+.3f} "
              f"[{res['paired'][f'{a}-{b}']['ci95'][0]:+.3f}, {res['paired'][f'{a}-{b}']['ci95'][1]:+.3f}]", flush=True)
    res["scores"] = cond
    json.dump(res, open(args.out, "w"), indent=1)
    print("wrote", args.out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "train", "test"])
    ap.add_argument("--ckpt", default=CKPT)
    ap.add_argument("--steps", type=int, default=5000)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--k", type=int, default=20)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--reps", type=int, default=4)
    ap.add_argument("--out", default="runs/b2/disc_text_test.json")
    args = ap.parse_args()
    {"build": build, "train": train, "test": test}[args.cmd](args)


if __name__ == "__main__":
    main()
