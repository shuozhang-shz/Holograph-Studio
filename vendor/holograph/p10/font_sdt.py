"""P10 (2026-11-27): neat and still written. The user: the font presets are neat but every stroke
looks drawn; SDT's look like a real person but are not the neatest. Take each part from where it
is good:
  strokes   from SDT (real pen trajectories: hooks, curves, run-on strokes, lengths as written)
  layout    from the font (Make Me a Hanzi medians, the balanced structure of a regular hand)
SDT's strokes and the font's medians are both in writing order; a monotone alignment (DTW on
stroke centres) groups them into blocks (one SDT stroke for two medians = a run-on; two SDT
strokes for one median = a broken stroke), and every block is moved / scaled / turned a fraction
`pull` of the way onto its medians. The SDT block keeps its own shape.

  python -m p10.font_sdt                                   # GPU: runs/p10/font_sdt.png (styles compared)
  python -m p10.font_sdt --build kaipen mmah 楷书手写       # preset: SDT with the font's style references

Result (runs/p10/font_sdt.png): SDT with a font's style references, drafts chosen as for neatest,
is clearly more upright and regular than neatest and keeps real strokes; the layout pull adds
little and now and then breaks a character, so the presets do not use it.
"""
import argparse
import os
import pickle

import numpy as np

from p10.font_hand import _render, _resample, _rot, mmah


def _norm(strokes, ref):
    P = np.concatenate(ref)
    lo, hi = P.min(0), P.max(0)
    return [(s - lo) / np.maximum(hi - lo, 1e-6) for s in strokes], (lo, hi)


def _blocks(A, B):
    """monotone alignment of stroke sequences A, B (lists of point arrays, same frame) -> [(ia, ib)]"""
    ca = np.array([s.mean(0) for s in A])
    cb = np.array([s.mean(0) for s in B])
    C = np.hypot(*(ca[:, None] - cb[None]).transpose(2, 0, 1))
    n, m = C.shape
    D = np.full((n + 1, m + 1), np.inf)
    D[0, 0] = 0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i, j] = C[i - 1, j - 1] + min(D[i - 1, j - 1], D[i - 1, j], D[i, j - 1])
    path, i, j = [], n, m
    while i > 0 and j > 0:
        path.append((i - 1, j - 1))
        k = np.argmin([D[i - 1, j - 1], D[i - 1, j], D[i, j - 1]])
        i, j = (i - 1, j - 1) if k == 0 else (i - 1, j) if k == 1 else (i, j - 1)
    path = path[::-1]
    blocks = [[{path[0][0]}, {path[0][1]}]]
    for (i0, j0), (i1, j1) in zip(path, path[1:]):
        if i1 != i0 and j1 != j0:
            blocks.append([set(), set()])
        blocks[-1][0].add(i1)
        blocks[-1][1].add(j1)
    return [(sorted(a), sorted(b)) for a, b in blocks]


def blend(sdt, med, pull=0.7):
    """SDT strokes moved toward the font's layout; returns strokes in SDT's frame"""
    sdt = [np.asarray(s, np.float64) for s in sdt if len(s)]
    S, (lo, hi) = _norm(sdt, sdt)
    M, _ = _norm(med, med)
    if len(S) == 0 or len(M) == 0:
        return sdt
    M = [_resample(m, 0.01) for m in M]
    out = [None] * len(S)
    for ia, ib in _blocks([_resample(s, 0.01) for s in S], M):
        P = np.concatenate([_resample(S[i], 0.01) for i in ia])
        Q = np.concatenate([M[j] for j in ib])
        cp, cq = P.mean(0), Q.mean(0)
        r = np.clip(np.sqrt(((Q - cq) ** 2).sum(1).mean() / max(((P - cp) ** 2).sum(1).mean(), 1e-9)), 0.6, 1.6)
        th = 0.0
        if len(ia) == 1 and len(ib) == 1:
            vp, vq = S[ia[0]][-1] - S[ia[0]][0], M[ib[0]][-1] - M[ib[0]][0]
            if np.hypot(*vp) > 0.15 and np.hypot(*vq) > 0.15:
                th = np.arctan2(vq[1], vq[0]) - np.arctan2(vp[1], vp[0])
                th = (th + np.pi) % (2 * np.pi) - np.pi
                th = th if abs(th) < np.radians(35) else 0.0
        T = _rot(pull * th) * r ** pull
        for i in ia:
            out[i] = (S[i] - cp) @ T.T + cp + pull * (cq - cp)
    return [s * (hi - lo) + lo for s in out]


def font_style(source, refs="永我的是你们国说道题解得数想写"):
    """15 SDT style references drawn from a font's centre lines (as the preset kits are made)"""
    from bench.b1_cross import render
    from p10.font_hand import FONTS, outline
    lib = mmah(set(refs)) if source == "mmah" else outline(list(refs), FONTS[source])
    return np.stack([render(lib[c], width=1) for c in refs]).astype(np.uint8)


def build(name, source, zh, n=3500, base="data/p3/preset_neatest"):
    """a preset: preset_neatest's letters, digits, symbols, page style and tidy settings; Chinese
    from SDT with the font's style references, drafts chosen as for neatest"""
    import shutil
    from p10.library import common
    from p10.neatest import generate
    d = f"data/p3/preset_{name}"
    if os.path.exists(d):
        shutil.rmtree(d)
    os.makedirs(d)
    for f in ("kit.pkl", "gen.pkl", "targets.json", "calib.json"):
        if os.path.exists(os.path.join(base, f)):
            shutil.copy(os.path.join(base, f), d)
    kit = pickle.load(open(f"{d}/kit.pkl", "rb"))
    gen = pickle.load(open(f"{d}/gen.pkl", "rb"))
    kit["zh_style"] = font_style(source)
    pre = dict(kit["preset"])
    pre.update(name=name, zh=zh, chinese_style_from=source)
    pre.pop("zh_writers", None)
    kit["preset"] = pre
    gen["cjk"], gen["own_cjk"] = {}, {}
    pickle.dump(kit, open(f"{d}/kit.pkl", "wb"))
    pickle.dump(gen, open(f"{d}/gen.pkl", "wb"))
    chars = common(n)
    gen = generate(name, chars)
    print(name, "library:", sum(1 for c in chars if gen["cjk"].get(c)), "of", len(chars), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", nargs=3, metavar=("NAME", "SOURCE", "ZH"))
    ap.add_argument("--chars", default="概率论与数理统计作业设求解令则随机变量的密度为")
    ap.add_argument("--styles", nargs="+", default=["mmah", "lxgw", "yozai", "xiaolai"])
    ap.add_argument("--drafts", type=int, default=12)
    ap.add_argument("--pull", type=float, default=0.35)
    ap.add_argument("--out", default="runs/p10/font_sdt.png")
    a = ap.parse_args()
    if a.build:
        build(*a.build)
        return
    from PIL import Image
    from bench.b1_cross import SDT
    from bench.b2_pot import load_recog
    from p10.neatest import TEMP, choose
    from p2.generate import ZH_CONTENT, load_sdt, run
    chars = list(a.chars)
    med = mmah(set(chars))
    zc = pickle.load(open(ZH_CONTENT, "rb"))
    m = load_sdt("configs/CHINESE_CASIA.yml", os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"))
    rec, cls = load_recog("runs/b2/recog.pt")
    rec.eval()
    neat = pickle.load(open("data/p3/preset_neatest/gen.pkl", "rb"))["cjk"]
    cols = [("neatest", {c: neat.get(c, []) for c in chars})]
    for src in a.styles:
        st = font_style(src)
        o = {c: [] for c in chars}
        for v in range(a.drafts):
            for c, s in run(m, st, zc, chars, TEMP, 120, seed=v).items():
                o[c].append(s)
        ch = choose(o, rec, cls)
        cols.append((src, ch))
        if src == "mmah":
            cols.append(("mmah+layout", {c: [blend(g, med[c], a.pull) for g in v] for c, v in ch.items()}))
    blank = np.full((80, 80), 255, np.uint8)
    sep = np.full((80, 8), 160, np.uint8)
    rows = []
    for c in chars:
        row = []
        for _, d in cols:
            row += ([_render(g, 80) for g in d.get(c, [])[:3]] + [blank] * 3)[:3] + [sep]
        rows.append(np.concatenate(row, 1))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    Image.fromarray(np.concatenate(rows, 0)).save(a.out)
    pickle.dump(cols, open(a.out.replace(".png", ".pkl"), "wb"))
    print(a.out, "columns:", [n for n, _ in cols], flush=True)


if __name__ == "__main__":
    main()
