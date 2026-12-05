"""B1 scorer v2: a learned writer-identification scorer to replace chamfer distance.

Chamfer distance between one glyph and another writer's single sample of the same character
is a coarse, noisy judge of "is this the same writer". Here a glyph CNN is trained so that
glyphs written by the same person -- *different* characters -- embed close together
(InfoNCE over set means, set size 1..8). It is trained only on SDT English's train-split
writers (CASIA has one sample per character per writer, so same-character pairs do not
exist; cross-character identity is what is learned).

Scoring (rescore): the gallery is the 137 B1 test writers only -- writers neither the scorer,
the style embedding nor SDT ever saw -- so no gallery member is a memorised training writer.
For every method, each candidate glyph of character c is compared with every gallery
writer's real glyph of c (glyph level), and the 21 candidates together with each writer's
21 real glyphs (writer level). Chamfer is recomputed on the same gallery for comparison.

  python -m bench.b1_score glyphs
  python -m bench.b1_score train
  python -m bench.b1_score rescore
  python -m bench.b1_score cues
"""
import argparse
import json
import os
import pickle
import random

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from .b1_cross import EN, TEST, chamfer_matrix, load_latin, points, render, summarise
from .b1_style import CACHE, V1, Encoder

GLYPHS = "data/bench/b1_glyphs.pkl"


# ---------- data ----------

def build_glyphs(args):
    latin, split_of = load_latin()
    out = {"split": split_of, "labels": {}, "imgs": {}}
    for i, (w, chars) in enumerate(sorted(latin.items())):
        labs = sorted(chars)
        out["labels"][w] = labs
        out["imgs"][w] = np.stack([render(chars[c]) for c in labs]).astype(np.uint8)
        if i % 200 == 0:
            print(f"  {i}/{len(latin)}", flush=True)
    pickle.dump(out, open(GLYPHS, "wb"), protocol=4)
    print(f"rendered {len(out['imgs'])} writers -> {GLYPHS}")


# ---------- model ----------

class GlyphNet(nn.Module):
    """One glyph -> unit 128-d writer embedding. Keeps the 4x4 layout (no global pooling)."""

    def __init__(self, out=128):
        super().__init__()
        def block(i, o):
            return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(),
                                 nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(), nn.MaxPool2d(2))
        self.cnn = nn.Sequential(block(1, 32), block(32, 64), block(64, 128), block(128, 256), nn.Flatten())
        self.head = nn.Sequential(nn.Dropout(0.2), nn.Linear(256 * 16, 512), nn.ReLU(), nn.Linear(512, out))

    def forward(self, imgs):
        x = 1.0 - imgs.float().view(-1, 1, 64, 64) / 255.0
        return F.normalize(self.head(self.cnn(x)), dim=1)


def set_embed(e, k):
    """(B*k, d) glyph embeddings -> (B, d) unit set embeddings."""
    return F.normalize(e.view(-1, k, e.shape[1]).mean(1), dim=1)


def shift(x, rng, m=2):
    """Random translation by up to m pixels, white fill. x (N, 64, 64) uint8 numpy."""
    out = np.full_like(x, 255)
    for i in range(len(x)):
        dy, dx = rng.integers(-m, m + 1, 2)
        src = x[i, max(0, -dy):64 - max(0, dy), max(0, -dx):64 - max(0, dx)]
        out[i, max(0, dy):max(0, dy) + src.shape[0], max(0, dx):max(0, dx) + src.shape[1]] = src
    return out


def info_nce(a, b, t):
    logits = a @ b.T / t
    y = torch.arange(len(a), device=a.device)
    return (F.cross_entropy(logits, y) + F.cross_entropy(logits.T, y)) / 2


def ranks(S, target=None):
    """S (n, m) similarity; target[i] the correct column (default i). Normalised rank, top-1."""
    n = len(S)
    target = torch.arange(n, device=S.device) if target is None else target
    own = S[torch.arange(n), target][:, None]
    r = (S > own).sum(1).float() / (S.shape[1] - 1)
    return r, r == 0


def train(args):
    G = pickle.load(open(GLYPHS, "rb"))
    test_set = set(json.load(open(V1))["sdt_en_test_split"])
    pool = sorted(w for w, s in G["split"].items() if s == "train" and len(G["labels"][w]) >= 40)
    assert not test_set & set(pool)
    random.Random(1).shuffle(pool)
    n_val = len(pool) // 10
    val_w, tr_w = sorted(pool[:n_val]), sorted(pool[n_val:])
    print(f"{len(tr_w)} training writers, {len(val_w)} validation writers (SDT English train split)")
    dev = "cuda"
    model = GlyphNet().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, args.lr, total_steps=args.steps, pct_start=0.05)
    rng = np.random.default_rng(0)
    T = lambda x: torch.tensor(x, device=dev)

    def pair(ws, k, aug):
        a, b = [], []
        for w in ws:
            idx = rng.choice(len(G["labels"][w]), 2 * k, replace=False)
            a.append(G["imgs"][w][idx[:k]])
            b.append(G["imgs"][w][idx[k:]])
        a, b = np.concatenate(a), np.concatenate(b)
        if aug:
            a, b = shift(a, rng), shift(b, rng)
        return T(a), T(b)

    @torch.no_grad()
    def evaluate(reps=5):
        model.eval()
        out = {}
        for k in (1, 15):
            r, t1 = [], []
            for _ in range(reps):
                a, b = pair(val_w, k, False)
                rr, tt = ranks(set_embed(model(a), k) @ set_embed(model(b), k).T)
                r.append(rr.mean().item())
                t1.append(tt.float().mean().item())
            out[f"k{k}_rank"], out[f"k{k}_top1"] = float(np.mean(r)), float(np.mean(t1))
        model.train()
        return out

    best, hist = 1.0, []
    for step in range(1, args.steps + 1):
        k = int(rng.integers(1, 9))
        ws = list(rng.choice(tr_w, args.batch, replace=False))
        a, b = pair(ws, k, True)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            ea, eb = model(a), model(b)
        loss = info_nce(set_embed(ea.float(), k), set_embed(eb.float(), k), args.t)
        opt.zero_grad()
        loss.backward()
        opt.step()
        sched.step()
        if step % args.eval_every == 0:
            v = evaluate()
            hist.append({"step": step, "loss": float(loss), **v})
            print(f"step {step} loss {loss.item():.3f} val " + " ".join(f"{a} {b:.3f}" for a, b in v.items())
                  + f" (chance rank 0.5, top1 {1 / len(val_w):.3f})", flush=True)
            if v["k1_rank"] < best:
                best = v["k1_rank"]
                torch.save({"model": model.state_dict(), "step": step, "val": v, "val_writers": val_w}, args.scorer)
    json.dump(hist, open(args.scorer + ".hist.json", "w"), indent=1)
    print("best val k1 rank", best, "->", args.scorer)


# ---------- candidates for every B1 method ----------

def load_all(dev):
    C = pickle.load(open(CACHE, "rb"))
    G = pickle.load(open(GLYPHS, "rb"))
    v1 = json.load(open(V1))
    latin, _ = load_latin()
    return C, G, v1, latin


def glyph(G, w, c):
    return G["imgs"][w][G["labels"][w].index(c)]


@torch.no_grad()
def candidates(args, C, G, v1, latin, dev):
    """{method: {(w, c): 64x64 image}} on the 137 test writers."""
    zh_refs, en_refs = v1["zh_refs"], v1["en_refs"]
    test_w = sorted(v1["sdt_en_test_split"])
    donors = sorted(w for w, s in C["split"].items() if s == "train" and all(c in latin.get(w, {}) for c in TEST)
                    and all(c in C["zh_labels"][w] for c in zh_refs) and all(c in C["en_labels"][w] for c in en_refs))
    T = lambda x: torch.tensor(np.asarray(x), device=dev)
    img = lambda w, script, c: C[script][w][C[f"{script}_labels"][w].index(c)]

    ck = torch.load(args.ckpt, map_location=dev, weights_only=False)
    enc = Encoder().to(dev)
    enc.load_state_dict(ck["model"])
    enc.eval()

    def embed(ws, script, chars_of):
        return torch.cat([enc(T(np.stack([np.stack([img(w, script, c) for c in chars_of(w)]) for w in ws[i:i + 64]])), script)
                          for i in range(0, len(ws), 64)])
    q_zh = embed(test_w, "zh", lambda w: zh_refs)
    q_en = embed(test_w, "en", lambda w: en_refs)
    d_en = embed(donors, "en", lambda w: [c for c in C["en_labels"][w] if c not in TEST][:15])

    rng = np.random.default_rng(0)
    zh_pts_t = T(np.stack([[points(img(w, "zh", c), rng) for c in zh_refs] for w in test_w])).float()
    zh_pts_d = T(np.stack([[points(img(w, "zh", c), rng) for c in zh_refs] for w in donors])).float()
    D_zh = torch.stack([chamfer_matrix(zh_pts_t[:, k], zh_pts_d[:, k]) for k in range(len(zh_refs))]).mean(0)
    en_t = {c: T(np.stack([points(glyph(G, w, c), rng) for w in test_w])).float() for c in en_refs}
    en_d = {c: T(np.stack([points(glyph(G, w, c), rng) for w in donors])).float() for c in en_refs}
    D_en = torch.stack([chamfer_matrix(en_t[c], en_d[c]) for c in en_refs]).mean(0)
    rng_r = np.random.default_rng(1)
    orders = {
        "ret_zh_chamfer": torch.argsort(D_zh, 1).cpu().numpy(),
        "ret_en_chamfer": torch.argsort(D_en, 1).cpu().numpy(),
        "learned_zh": torch.argsort(-(q_zh @ d_en.T), 1).cpu().numpy(),
        "learned_en": torch.argsort(-(q_en @ d_en.T), 1).cpu().numpy(),
        "random": np.stack([rng_r.permutation(len(donors)) for _ in test_w]),
    }
    top1 = {m: {w: donors[o[i, 0]] for i, w in enumerate(test_w)} for m, o in orders.items()}
    cand = {f"{m}_k1": {(w, c): glyph(G, top1[m][w], c) for w in test_w for c in TEST} for m in orders}

    from .b1_cross import sdt_generate, sdt_model
    content = pickle.load(open(f"{EN}/English_content.pkl", "rb"))
    sdt = sdt_model(args.sdt_en, "configs/English_CASIA.yml")
    styles = {"sdt_own_letters": {w: w for w in test_w}, "sdt_learned_zh_k1": top1["learned_zh"],
              "sdt_random_k1": top1["random"]}
    for name, src in styles.items():
        st = [np.stack([img(src[w], "en", c) for c in en_refs]) for w in test_w]
        gen = {}
        for i in range(0, len(test_w), 32):
            for w, g in zip(test_w[i:i + 32], sdt_generate(sdt, st[i:i + 32], content, TEST, args.temp, seed=i)):
                gen[w] = g
        cand[name] = {(w, c): render(gen[w][c]) for w in test_w for c in TEST}
        print("generated", name, flush=True)
    return cand, test_w, donors


# ---------- scoring ----------

@torch.no_grad()
def score_all(cand, test_w, G, scorer, dev, seed=0, use_chamfer=True, items=None):
    """Glyph- and writer-level ranks of each method under chamfer and the learned scorer."""
    T = lambda x: torch.tensor(np.asarray(x), device=dev)
    n = len(test_w)
    rng_ctl = random.Random(3)
    other = [test_w.index(rng_ctl.choice([v for v in test_w if v != w])) for w in test_w]
    other = torch.tensor(other, device=dev)
    idx = torch.arange(n, device=dev)
    rng = np.random.default_rng(seed)
    emb = lambda ims: torch.cat([scorer(T(np.stack(ims[i:i + 512]))) for i in range(0, len(ims), 512)])
    real_img = {c: [glyph(G, w, c) for w in test_w] for c in TEST}
    real_emb = {c: emb(real_img[c]) for c in TEST}
    real_pts = {c: T(np.stack([points(im, rng) for im in real_img[c]])).float() for c in TEST}
    real_set = F.normalize(torch.stack([real_emb[c] for c in TEST]).mean(0), dim=1)

    per_item = {}

    def summary(S_of, tag):
        """S_of: {c: (n, n) similarity, row = candidate writer, col = gallery writer}."""
        own, oth = {}, {}
        for c, S in S_of.items():
            r1, t1 = ranks(S)
            r2, t2 = ranks(S[other], idx)          # other writer's candidate, judged against w
            for i, w in enumerate(test_w):
                own[(w, c)] = (float(r1[i]), bool(t1[i]))
                oth[(w, c)] = (float(r2[i]), bool(t2[i]))
        per_item[tag] = np.array([own[k][0] for k in sorted(own)])
        return summarise(own, oth, n)

    out = {}
    for m, cd in cand.items():
        e = {c: emb([cd[(w, c)] for w in test_w]) for c in TEST}
        S_learn = {c: e[c] @ real_emb[c].T for c in TEST}
        cand_set = F.normalize(torch.stack([e[c] for c in TEST]).mean(0), dim=1)
        out[m] = {}
        if use_chamfer:
            S_cham = {c: -chamfer_matrix(T(np.stack([points(cd[(w, c)], rng) for w in test_w])).float(), real_pts[c])
                      for c in TEST}
            out[m]["chamfer_glyph"] = summary(S_cham, (m, "chamfer_glyph"))
            out[m]["chamfer_writer"] = summary({"all": torch.stack(list(S_cham.values())).mean(0)}, (m, "chamfer_writer"))
        out[m]["learned_glyph"] = summary(S_learn, (m, "learned_glyph"))
        out[m]["learned_writer"] = summary({"all": cand_set @ real_set.T}, (m, "learned_writer"))
        print(m, " ".join(f"{k} {v['own_rank']:.3f} ({v['own_minus_other']:+.3f})" for k, v in out[m].items()),
              flush=True)
    # scorer's own ceiling: the writer's real *other* letters (not the 21 test characters)
    own_other = [[glyph(G, w, c) for c in G["labels"][w] if c not in TEST] for w in test_w]
    q = torch.stack([F.normalize(emb(ims).mean(0), dim=0) for ims in own_other])
    g1 = [ranks(q @ real_emb[c].T) for c in TEST]
    gw = ranks(q @ real_set.T)
    out["_ceiling_own_other_letters"] = {
        "glyph_rank": float(torch.stack([r for r, _ in g1]).mean()),
        "glyph_top1": float(torch.stack([t.float() for _, t in g1]).mean()),
        "writer_rank": float(gw[0].mean()), "writer_top1": float(gw[1].float().mean()),
        "n_other_letters_mean": float(np.mean([len(x) for x in own_other]))}
    print("ceiling (own other letters):", out["_ceiling_own_other_letters"], flush=True)
    # paired comparisons between methods (same test items): mean own-rank difference a - b
    pairs = [("learned_zh_k1", "ret_zh_chamfer_k1"), ("sdt_learned_zh_k1", "learned_zh_k1"),
             ("learned_zh_k1", "learned_en_k1"), ("learned_en_k1", "ret_en_chamfer_k1"),
             ("sdt_own_letters", "learned_en_k1"), ("sdt_learned_zh_k1", "sdt_own_letters")]
    out["_paired"] = {}
    bs_rng = np.random.default_rng(0)
    for a, b in pairs:
        if a not in cand or b not in cand:
            continue
        for lvl in ("chamfer_glyph", "learned_glyph", "chamfer_writer", "learned_writer"):
            if (a, lvl) not in per_item:
                continue
            d = per_item[(a, lvl)] - per_item[(b, lvl)]
            bs = [d[bs_rng.integers(0, len(d), len(d))].mean() for _ in range(5000)]
            out["_paired"][f"{a} - {b} | {lvl}"] = {
                "diff": float(d.mean()), "ci95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]}
    for k, v in out["_paired"].items():
        print(f"{k}: {v['diff']:+.3f} [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}]")
    if items is not None:
        items.update(per_item)
    return out


def rescore(args):
    dev = "cuda"
    C, G, v1, latin = load_all(dev)
    ck = torch.load(args.scorer, map_location=dev, weights_only=False)
    assert not set(ck["val_writers"]) & set(v1["sdt_en_test_split"])
    scorer = GlyphNet().to(dev)
    scorer.load_state_dict(ck["model"])
    scorer.eval()
    print(f"scorer step {ck['step']} val {ck['val']}")
    cache = args.out[:-5] + "_cand.pkl"
    if args.reuse and os.path.exists(cache):
        d = pickle.load(open(cache, "rb"))
        cand, test_w, donors = d["cand"], d["test_w"], d.get("donors", [])
        print("reusing candidates from", cache)
    else:
        cand, test_w, donors = candidates(args, C, G, v1, latin, dev)
    res = {"scorer_step": ck["step"], "scorer_val": ck["val"], "gallery": len(test_w), "donors": len(donors),
           "methods": score_all(cand, test_w, G, scorer, dev)}
    json.dump(res, open(args.out, "w"), indent=1)
    pickle.dump({"cand": cand, "test_w": test_w, "donors": donors}, open(cache, "wb"), protocol=4)
    print("wrote", args.out)


# ---------- how much does more input help? ----------

@torch.no_grad()
def curve(args):
    """Borrow the top-1 donor's real letters, as in v4's learned_zh_k1 / learned_en_k1, but vary
    how many of the test writer's characters the v2 embedding sees (Chinese: up to 415; own
    non-test letters: up to 41) and how many letters describe each donor (15 or all 41).
    Several random draws per size; scored by the learned scorer on the 137-writer gallery."""
    dev = "cuda"
    C, G, v1, latin = load_all(dev)
    zh_refs, en_refs = v1["zh_refs"], v1["en_refs"]
    test_w = sorted(v1["sdt_en_test_split"])
    donors = sorted(w for w, s in C["split"].items() if s == "train" and all(c in latin.get(w, {}) for c in TEST)
                    and all(c in C["zh_labels"][w] for c in zh_refs) and all(c in C["en_labels"][w] for c in en_refs))
    T = lambda x: torch.tensor(np.asarray(x), device=dev)
    ck = torch.load(args.ckpt, map_location=dev, weights_only=False)
    enc = Encoder().to(dev)
    enc.load_state_dict(ck["model"])
    enc.eval()
    sk = torch.load(args.scorer, map_location=dev, weights_only=False)
    scorer = GlyphNet().to(dev)
    scorer.load_state_dict(sk["model"])
    scorer.eval()
    non_test = lambda w: [i for i, c in enumerate(C["en_labels"][w]) if c not in TEST]
    n_zh = min(len(C["zh_labels"][w]) for w in test_w)
    n_en = min(len(non_test(w)) for w in test_w)
    print(f"{len(test_w)} test writers (min {n_zh} Chinese, {n_en} non-test letters), {len(donors)} donors")
    one = lambda arr, script: enc(T(arr[None]), script)[0]
    donor_emb = {}
    for kd in (15, 41):
        donor_emb[kd] = torch.stack([one(C["en"][w][non_test(w)[:kd]], "en") for w in donors])
    truth = torch.stack([one(C["en"][w][non_test(w)[:15]], "en") for w in test_w])   # embedding-space truth
    res = {"n_zh_max": n_zh, "n_en_max": n_en, "points": []}
    grids = {"zh": [n for n in (1, 3, 5, 10, 15, 30, 50, 100, 200, 400) if n <= n_zh] + [n_zh],
             "en": [n for n in (1, 3, 5, 10, 15, 30) if n <= n_en] + [n_en]}
    for side, grid in grids.items():
        for n in sorted(set(grid)):
            for kd in (15, 41):
                seeds = [0] if n == (n_zh if side == "zh" else n_en) else list(range(args.seeds))
                items, emb_r = {}, []
                for sd in seeds:
                    rng = np.random.default_rng(1000 * sd + n)
                    qs = []
                    for w in test_w:
                        pool = (np.arange(len(C["zh_labels"][w])) if side == "zh" else np.array(non_test(w)))
                        pick = rng.choice(pool, n, replace=False)
                        qs.append(one(C[side][w][pick], side))
                    q = torch.stack(qs)
                    emb_r.append(float(ranks(q @ truth.T)[0].mean()))
                    top = torch.argmax(q @ donor_emb[kd].T, 1).cpu().numpy()
                    cand = {f"{side}_n{n}_d{kd}_s{sd}": {(w, c): glyph(G, donors[top[i]], c)
                                                         for i, w in enumerate(test_w) for c in TEST}}
                    score_all(cand, test_w, G, scorer, dev, use_chamfer=False, items=items)
                pt = {"side": side, "n": n, "donor_letters": kd, "seeds": len(seeds),
                      "embedding_rank": float(np.mean(emb_r))}
                for lvl in ("learned_glyph", "learned_writer"):
                    per = np.mean([v for (m, l), v in items.items() if l == lvl], 0)   # mean over draws
                    if lvl == "learned_glyph":
                        per = per.reshape(len(test_w), len(TEST)).mean(1)        # per writer, keys sorted by w
                    bs = np.random.default_rng(0)
                    b = [per[bs.integers(0, len(per), len(per))].mean() for _ in range(2000)]
                    pt[lvl] = {"own_rank": float(per.mean()),
                               "ci95": [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))]}
                res["points"].append(pt)
                print(f"== {side} n={n} donor_letters={kd}: embedding {pt['embedding_rank']:.3f} "
                      f"glyph {pt['learned_glyph']['own_rank']:.3f} writer {pt['learned_writer']['own_rank']:.3f} "
                      f"{pt['learned_writer']['ci95']}", flush=True)
                json.dump(res, open(args.out_curve, "w"), indent=1)
    print("wrote", args.out_curve)


# ---------- does the style embedding use non-shape cues? ----------

def normalise_ink(x):
    """Re-draw every image at one stroke width (1 px): binarise and skeletonise. The inputs'
    strokes are already about 1 px, so this removes width and grey-level cues with little shift."""
    from skimage.morphology import skeletonize
    out = np.empty_like(x)
    for i in range(len(x)):
        out[i] = np.where(skeletonize(x[i] < 128), 0, 255).astype(np.uint8)
    return out


def refit(x):
    """Crop to the ink bounding box and rescale it to fill the 64x64 frame (keeps aspect)."""
    from PIL import Image
    out = np.full_like(x, 255)
    for i in range(len(x)):
        ys, xs = np.where(x[i] < 128)
        if not len(ys):
            continue
        crop = Image.fromarray(x[i][ys.min():ys.max() + 1, xs.min():xs.max() + 1])
        s = 56 / max(crop.size)
        crop = crop.resize((max(1, round(crop.size[0] * s)), max(1, round(crop.size[1] * s))))
        out[i, (64 - crop.size[1]) // 2:(64 - crop.size[1]) // 2 + crop.size[1],
               (64 - crop.size[0]) // 2:(64 - crop.size[0]) // 2 + crop.size[0]] = np.asarray(crop)
    return out


@torch.no_grad()
def cues(args):
    """zh -> en retrieval among the 137 test writers with the v2 embedding, before and after
    removing stroke width and glyph size/position from the input images; plus how much of a
    writer's ink width and glyph size carry over from Chinese to Latin."""
    from skimage.morphology import skeletonize
    dev = "cuda"
    C = pickle.load(open(CACHE, "rb"))
    v1 = json.load(open(V1))
    zh_refs = v1["zh_refs"]
    test_w = sorted(v1["sdt_en_test_split"])
    ck = torch.load(args.ckpt, map_location=dev, weights_only=False)
    enc = Encoder().to(dev)
    enc.load_state_dict(ck["model"])
    enc.eval()
    T = lambda x: torch.tensor(np.asarray(x), device=dev)
    zh = {w: C["zh"][w][[C["zh_labels"][w].index(c) for c in zh_refs]] for w in test_w}
    en = {w: C["en"][w][[i for i, c in enumerate(C["en_labels"][w]) if c not in TEST][:15]] for w in test_w}

    def stats(ims):
        ink = (ims < 128)
        frac = ink.mean((1, 2))
        h = np.array([np.ptp(np.where(m.any(1))[0]) + 1 if m.any() else 0 for m in ink])
        wd = np.array([np.ptp(np.where(m.any(0))[0]) + 1 if m.any() else 0 for m in ink])
        sk = np.array([skeletonize(m).sum() for m in ink])
        return {"stroke_width": float((ink.sum((1, 2)) / np.maximum(sk, 1)).mean()), "ink": float(frac.mean()),
                "box": float(np.maximum(h, wd).mean())}
    st = {w: (stats(zh[w]), stats(en[w])) for w in test_w}
    out = {"cross_script_corr": {}}
    for key in ("stroke_width", "ink", "box"):
        a = np.array([st[w][0][key] for w in test_w])
        b = np.array([st[w][1][key] for w in test_w])
        out["cross_script_corr"][key] = {"pearson": float(np.corrcoef(a, b)[0, 1]),
                                         "zh_mean": float(a.mean()), "zh_sd": float(a.std()),
                                         "en_mean": float(b.mean()), "en_sd": float(b.std())}
    print("writer-level zh vs en correlation:", json.dumps(out["cross_script_corr"]), flush=True)

    variants = {"as_is": lambda x: x, "one_stroke_width": normalise_ink, "refit_box": refit,
                "both": lambda x: refit(normalise_ink(x))}
    out["retrieval_zh_to_en"] = {}
    for name, f in variants.items():
        qz = enc(T(np.stack([f(zh[w]) for w in test_w])), "zh")
        qe = enc(T(np.stack([f(en[w]) for w in test_w])), "en")
        r, t = ranks(qz @ qe.T)
        out["retrieval_zh_to_en"][name] = {"rank": float(r.mean()), "top1": float(t.float().mean())}
        print(name, out["retrieval_zh_to_en"][name], flush=True)
    # a cue-only baseline: rank writers by distance in (stroke width, ink, box) between their zh and en
    keys = [k for k in ("stroke_width", "ink", "box") if out["cross_script_corr"][k]["zh_sd"] > 0]
    fz = np.array([[st[w][0][k] for k in keys] for w in test_w])
    fe = np.array([[st[w][1][k] for k in keys] for w in test_w])
    fz, fe = (fz - fz.mean(0)) / fz.std(0), (fe - fe.mean(0)) / fe.std(0)
    S = -torch.cdist(T(fz).float(), T(fe).float())
    r, t = ranks(S)
    out["retrieval_zh_to_en"]["cue_stats_only"] = {"features": keys, "rank": float(r.mean()), "top1": float(t.float().mean())}
    print("cue_stats_only", out["retrieval_zh_to_en"]["cue_stats_only"], flush=True)
    json.dump(out, open(args.out_cues, "w"), indent=1)
    print("wrote", args.out_cues)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["glyphs", "train", "rescore", "cues", "curve"])
    ap.add_argument("--scorer", default="runs/bench/b1_scorer.pt")
    ap.add_argument("--ckpt", default="runs/bench/b1_style.pt")
    ap.add_argument("--steps", type=int, default=12000)
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--t", type=float, default=0.07)
    ap.add_argument("--eval-every", type=int, default=500)
    ap.add_argument("--sdt-en", default="data/sdt_en/checkpoint-iter91999.pth")
    ap.add_argument("--temp", type=float, default=0.45)
    ap.add_argument("--out", default="runs/bench/b1_v4.json")
    ap.add_argument("--reuse", action="store_true", help="rescore: reuse the saved candidates")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--out-curve", default="runs/bench/b1_curve.json")
    ap.add_argument("--out-cues", default="runs/bench/b1_cues.json")
    args = ap.parse_args()
    {"glyphs": build_glyphs, "train": train, "rescore": rescore, "cues": cues, "curve": curve}[args.cmd](args)


if __name__ == "__main__":
    main()
