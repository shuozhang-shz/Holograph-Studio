"""B2 data: CASIA-OLHWDB2.0-2.2 online text pages (*.wptt).

Each page file is named <writer>-P<page>.wptt. It holds the page's strokes, the strokes of each
line, and each line's transcript (GB codes). There is no stroke-to-character segmentation; see
`segment` for the alignment we add.

  python -m bench.b2_text parse      # -> data/casia_text/pages.pkl
  python -m bench.b2_text stats
  python -m bench.b2_text segment    # -> data/casia_text/chars.pkl (per-character strokes and features)
  python -m bench.b2_text show       # -> runs/b2/segment_check.png

Segmentation: a line's strokes are written in order, one character after another, so each
character is a contiguous run of strokes. Dynamic programming splits the stroke sequence into
exactly as many runs as the transcript has characters. The cost of a run is
  - its width against the width expected for its kind (Chinese ~ line height, digit ~ half, punctuation small);
  - how far it overlaps the next run horizontally;
  - the largest empty horizontal gap inside it (two characters merged).
Line height H is re-estimated from the Chinese characters and the DP run twice.
"""
import argparse
import glob
import os
import pickle
import struct
from collections import Counter

import time

import numpy as np
import torch
import torch.nn.functional as F

from bench.glyph_features import char_features  # noqa: F401  (moved; re-exported for older callers)

RAW = "data/casia_text/raw"
PAGES = "data/casia_text/pages.pkl"
CHARS = "data/casia_text/chars.pkl"
EXP_W = {"cjk": (0.95, 0.22), "digit": (0.50, 0.18), "latin": (0.60, 0.25), "punct": (0.30, 0.25)}


def read_wptt(path):
    b = open(path, "rb").read()
    hsize = struct.unpack_from("<i", b, 0)[0]
    assert b[4:8] == b"WPTT", path
    code_len = struct.unpack_from("<h", b, hsize - 22)[0]
    o = hsize
    _sample_len, page_idx, n_strk = struct.unpack_from("<iii", b, o)
    o += 12
    strokes = []
    for _ in range(n_strk):
        n = struct.unpack_from("<H", b, o)[0]
        o += 2
        xy = np.frombuffer(b, "<u2", 2 * n, o).reshape(n, 2).astype(np.float32) / 10.0
        o += 4 * n
        strokes.append(xy)
    n_lines = struct.unpack_from("<H", b, o)[0]
    o += 2
    lines = []
    for _ in range(n_lines):
        ns = struct.unpack_from("<H", b, o)[0]
        o += 2
        idx = list(struct.unpack_from(f"<{ns}H", b, o))
        o += 2 * ns
        nc = struct.unpack_from("<H", b, o)[0]
        o += 2
        text = []
        for k in range(nc):
            code = b[o + k * code_len:o + (k + 1) * code_len]
            if code == b"\xff\xff":
                text.append("�")
            elif code[1:] == b"\x00":            # single-byte (ASCII) characters are stored as <c, 0>
                text.append(chr(code[0]))
            else:
                try:
                    text.append(code.decode("gbk"))
                except UnicodeDecodeError:
                    text.append("�")
        o += nc * code_len
        lines.append({"strokes": idx, "text": "".join(text)})
    assert o == len(b), (path, o, len(b))
    return {"page_idx": page_idx, "strokes": strokes, "lines": lines}


def kind(ch):
    if ch.isdigit() and ch.isascii():
        return "digit"
    if ch.isascii() and ch.isalpha():
        return "latin"
    if "０" <= ch <= "９":
        return "digit"                       # full-width digits
    if "Ａ" <= ch <= "Ｚ" or "ａ" <= ch <= "ｚ":
        return "latin"
    if "一" <= ch <= "鿿":
        return "cjk"
    return "punct"


def parse(args):
    out = []
    for path in sorted(glob.glob(args.raw_glob)):
        name = os.path.basename(path)[:-5]
        writer, page = name.split("-P")
        p = read_wptt(path)
        p.update(writer=int(writer) if writer.isdigit() else writer, page=int(page), split=path.split("/")[-2])
        out.append(p)
    pickle.dump(out, open(args.pages, "wb"))
    print(len(out), "pages ->", args.pages)


def stats(args):
    pages = pickle.load(open(PAGES, "rb"))
    per_w = {}
    for p in pages:
        c = per_w.setdefault(p["writer"], Counter())
        for ln in p["lines"]:
            c.update(kind(ch) for ch in ln["text"])
            c["lines"] += 1
            c["lines_with_digit"] += any(kind(ch) == "digit" for ch in ln["text"])
    print(len(pages), "pages,", len(per_w), "writers")
    for k in ("cjk", "digit", "latin", "punct", "lines", "lines_with_digit"):
        v = np.array([c[k] for c in per_w.values()])
        print(f"{k:18s} per writer: median {np.median(v):.0f}  p10 {np.percentile(v, 10):.0f}  "
              f"p90 {np.percentile(v, 90):.0f}  writers with >=10: {(v >= 10).sum()}")
    allc = Counter()
    for p in pages:
        for ln in p["lines"]:
            allc.update(ch for ch in ln["text"] if kind(ch) in ("digit", "latin"))
    print("digit/latin chars:", allc.most_common(40))
    p = pages[0]
    print("example", p["writer"], p["page"], len(p["strokes"]), "strokes;", [ln["text"] for ln in p["lines"][:3]])


def primitives(S, H, tol=0.08):
    """Group consecutive strokes whose x-intervals overlap (within tol*H) into primitive segments.
    Returns a list of (first stroke, end stroke, x0, x1, y0, y1)."""
    out = []
    for t, s in enumerate(S):
        a, b = s[:, 0].min(), s[:, 0].max()
        c, d = s[:, 1].min(), s[:, 1].max()
        if out and a < out[-1][3] + tol * H and b > out[-1][2] - tol * H:
            f, _, x0, x1, y0, y1 = out[-1]
            out[-1] = (f, t + 1, min(x0, a), max(x1, b), min(y0, c), max(y1, d))
        else:
            out.append((t, t + 1, a, b, c, d))
    return out


def segment_line(S, text, max_merge=6):
    """Split strokes S (in writing order) into len(text) characters: first into primitive segments
    (runs of x-overlapping strokes), then a DP merges consecutive primitives into characters.
    Returns (stroke bounds, cost per char, H) or None if the line has fewer primitives than characters."""
    N = len(text)
    if N == 0:
        return None
    kinds = [kind(ch) if ch != "\ufffd" else "cjk" for ch in text]
    ys = np.concatenate([s[:, 1] for s in S])
    H = 0.8 * (np.percentile(ys, 97) - np.percentile(ys, 3))
    for _ in range(2):
        Pm = primitives(S, H)
        M = len(Pm)
        if M < N:
            return None
        x0 = np.array([p[2] for p in Pm]); x1 = np.array([p[3] for p in Pm])
        y0 = np.array([p[4] for p in Pm]); y1 = np.array([p[5] for p in Pm])
        C = {k: np.full((M + 1, M + 1), np.inf) for k in set(kinds)}
        for i in range(M):
            for j in range(i + 1, min(M, i + max_merge) + 1):
                width = (x1[i:j].max() - x0[i:j].min()) / H
                height = (y1[i:j].max() - y0[i:j].min()) / H
                gaps = np.maximum(0.0, x0[i + 1:j] - x1[i:j - 1]) / H if j - i > 1 else np.zeros(0)
                for k in C:
                    mu, sd = EXP_W[k]
                    c = ((width - mu) / sd) ** 2 + 20.0 * float((np.maximum(0, gaps - 0.05) ** 2).sum())
                    if k == "punct":
                        c += ((height - 0.3) / 0.25) ** 2
                    C[k][i, j] = c
        D = np.full((N + 1, M + 1), np.inf)
        D[0, 0] = 0.0
        arg = np.zeros((N + 1, M + 1), int)
        for k in range(1, N + 1):
            T = D[k - 1][:, None] + C[kinds[k - 1]]
            arg[k] = np.argmin(T, 0)
            D[k] = T[arg[k], np.arange(M + 1)]
        if not np.isfinite(D[N, M]):
            return None
        pb = [M]
        for k in range(N, 0, -1):
            pb.append(arg[k, pb[-1]])
        pb = pb[::-1]
        bounds = [Pm[i][0] for i in pb[:-1]] + [len(S)]
        hs = [y1[pb[k]:pb[k + 1]].max() - y0[pb[k]:pb[k + 1]].min() for k in range(N) if kinds[k] == "cjk"]
        if len(hs) >= 3:
            H = float(np.median(hs))
    costs = [float(C[kinds[k]][pb[k], pb[k + 1]]) for k in range(N)]
    return bounds, costs, H


def _segment_page(p):
    out = []
    for li, ln in enumerate(p["lines"]):
        S = [p["strokes"][t] for t in ln["strokes"]]
        r = segment_line(S, ln["text"])
        if r is None:
            continue
        bounds, costs, H = r
        for k, ch in enumerate(ln["text"]):
            f = char_features(S[bounds[k]:bounds[k + 1]])
            f.update(writer=p["writer"], page=p["page"], line=li, pos=k, ch=ch, kind=kind(ch),
                     cost=costs[k], H=H, line_cost=float(np.mean(costs)), n_chars=len(ln["text"]),
                     strokes=(bounds[k], bounds[k + 1]))
            out.append(f)
    return out


def segment(args):
    from multiprocessing import Pool
    pages = pickle.load(open(PAGES, "rb"))
    with Pool(args.procs) as pool:
        rows = [r for rs in pool.imap(_segment_page, pages, chunksize=8) for r in rs]
    pickle.dump(rows, open(CHARS, "wb"))
    lc = np.array([r["line_cost"] for r in rows if r["pos"] == 0])
    print(f"{len(rows)} characters from {len(lc)} lines; line cost median {np.median(lc):.2f}, "
          f"p90 {np.percentile(lc, 90):.2f} -> {CHARS}")


def show(args):
    """Draw a few lines with each character's box, coloured by kind, for a visual check."""
    from PIL import Image, ImageDraw
    pages = pickle.load(open(PAGES, "rb"))
    rows = pickle.load(open(args.chars, "rb"))
    rng = np.random.default_rng(args.seed)
    by_line = {}
    for r in rows:
        by_line.setdefault((r["writer"], r["page"], r["line"]), []).append(r)
    keys = [k for k, v in by_line.items() if any(r["kind"] == "digit" for r in v)]
    keys = [keys[i] for i in rng.choice(len(keys), args.n, replace=False)]
    pg = {(p["writer"], p["page"]): p for p in pages}
    col = {"cjk": (40, 90, 200), "digit": (220, 60, 40), "latin": (30, 160, 60), "punct": (150, 150, 150)}
    tiles = []
    for key in keys:
        p = pg[key[:2]]
        ln = p["lines"][key[2]]
        S = [p["strokes"][t] for t in ln["strokes"]]
        P = np.concatenate(S)
        o, sc = P.min(0) - 4, 4.0
        size = ((P.max(0) - P.min(0) + 8) * sc).astype(int)
        im = Image.new("RGB", (int(size[0]), int(size[1])), "white")
        dr = ImageDraw.Draw(im)
        for s in S:
            q = [tuple(((pt - o) * sc).tolist()) for pt in s]
            if len(q) > 1:
                dr.line(q, fill="black", width=2)
        for r in by_line[key]:
            dr.rectangle([(r["x0"] - o[0]) * sc, (r["y0"] - o[1]) * sc, (r["x1"] - o[0]) * sc, (r["y1"] - o[1]) * sc],
                         outline=col[r["kind"]], width=2)
        tiles.append(im)
    W = min(max(t.width for t in tiles), 3000)
    tiles = [t if t.width <= W else t.resize((W, int(t.height * W / t.width))) for t in tiles]
    out = Image.new("RGB", (W, sum(t.height + 10 for t in tiles)), "white")
    y = 0
    for t in tiles:
        out.paste(t, (0, y))
        y += t.height + 10
    os.makedirs("runs/b2", exist_ok=True)
    out.save(args.out)
    print("wrote", args.out, [("".join(r["ch"] for r in by_line[k])) for k in keys])


# ---------- recogniser-guided alignment ----------

def fine_primitives(S, H):
    """Primitives that over-segment: merge only on real overlap, and re-split anything wider than 1.3 H."""
    out = []
    for f, e, x0, x1, y0, y1 in primitives(S, H, tol=-0.05):
        if x1 - x0 <= 1.3 * H or e - f == 1:
            out.append((f, e, x0, x1, y0, y1))
        else:
            out += [(f + a, f + b, *r) for a, b, *r in primitives(S[f:e], H, tol=-0.3)]
    return out


def _candidates(args):
    """CPU side for one page: primitives and rendered candidate characters for every line."""
    from .b1_cross import render
    p, max_merge = args
    res = []
    for li, ln in enumerate(p["lines"]):
        S = [p["strokes"][t] for t in ln["strokes"]]
        text = ln["text"]
        if not text or not S:
            continue
        ys = np.concatenate([s[:, 1] for s in S])
        H = 0.8 * (np.percentile(ys, 97) - np.percentile(ys, 3))
        Pm = fine_primitives(S, H)
        M = len(Pm)
        if M < len(text):
            continue
        spans, imgs, geo = [], [], []
        for i in range(M):
            for j in range(i + 1, min(M, i + max_merge) + 1):
                x0 = min(q[2] for q in Pm[i:j]); x1 = max(q[3] for q in Pm[i:j])
                if j > i + 1 and x1 - x0 > 2.0 * H:
                    break
                y0 = min(q[4] for q in Pm[i:j]); y1 = max(q[5] for q in Pm[i:j])
                gaps = [max(0.0, Pm[t + 1][2] - Pm[t][3]) / H for t in range(i, j - 1)]
                spans.append((i, j))
                imgs.append(render(S[Pm[i][0]:Pm[j - 1][1]]))
                geo.append(((x1 - x0) / H, (y1 - y0) / H, sum(max(0, g - 0.1) ** 2 for g in gaps)))
        res.append({"line": li, "H": H, "prims": [(q[0], q[1]) for q in Pm], "spans": spans,
                    "imgs": np.stack(imgs).astype(np.uint8), "geo": np.array(geo, np.float32)})
    return p["writer"], p["page"], res


def _dp(text, M, spans, cost_of):
    """Split M primitives into len(text) runs; cost_of(k, span index) -> cost."""
    N = len(text)
    by_end = {}
    for s, (i, j) in enumerate(spans):
        by_end.setdefault(j, []).append((i, s))
    D = np.full((N + 1, M + 1), np.inf)
    D[0, 0] = 0.0
    arg = np.full((N + 1, M + 1, 2), -1, int)
    for k in range(1, N + 1):
        for j in range(k, M + 1):
            best, bi = np.inf, None
            for i, s in by_end.get(j, ()):
                v = D[k - 1, i]
                if v == np.inf:
                    continue
                v = v + cost_of(k - 1, s)
                if v < best:
                    best, bi = v, (i, s)
            if bi is not None:
                D[k, j] = best
                arg[k, j] = bi
    if not np.isfinite(D[N, M]):
        return None
    out, j = [], M
    for k in range(N, 0, -1):
        i, s = arg[k, j]
        out.append(s)
        j = i
    return out[::-1]




def align(args):
    """Recogniser-guided segmentation of every line; writes per-character features like `segment`,
    plus the recogniser's log-probability of the transcript character and whether it is its top-1."""
    from multiprocessing import Pool
    from .b2_pot import Recog
    dev = "cuda"
    ck = torch.load(args.recog, map_location=dev, weights_only=False)
    classes = ck["classes"]
    cls = {c: i for i, c in enumerate(classes)}
    model = Recog(len(classes)).to(dev)
    model.load_state_dict(ck["model"])
    model.eval()
    pages = pickle.load(open(args.pages, "rb"))
    if args.limit:
        pages = [pages[i] for i in np.random.default_rng(0).choice(len(pages), args.limit, replace=False)]
    key = {(p["writer"], p["page"]): p for p in pages}
    rows, n_lines, n_fail = [], 0, 0
    t0 = time.time()
    import multiprocessing as mp
    # spawn: the server caps each user at 64 GB, and forked workers end up copying the parent's data
    with mp.get_context("spawn").Pool(args.procs) as pool:
        for n_p, (writer, page, res) in enumerate(pool.imap(_candidates, [(p, args.max_merge) for p in pages],
                                                             chunksize=2)):
            p = key[(writer, page)]
            for r in res:
                n_lines += 1
                ln = p["lines"][r["line"]]
                text = ln["text"]
                S = [p["strokes"][t] for t in ln["strokes"]]
                with torch.no_grad():
                    lp = torch.cat([F.log_softmax(model(torch.from_numpy(r["imgs"][a:a + 4096]).to(dev)).float(), 1)
                                    for a in range(0, len(r["imgs"]), 4096)]).cpu().numpy()
                top = lp.argmax(1)
                lab = [cls.get(ch, -1) for ch in text]
                kinds = [kind(ch) for ch in text]
                geo = r["geo"]

                def cost_of(k, s):
                    v = -lp[s, lab[k]] if lab[k] >= 0 else 3.0
                    mu, sd = EXP_W[kinds[k] if kinds[k] in EXP_W else "cjk"]
                    return v + args.w_geo * (((geo[s, 0] - mu) / (2 * sd)) ** 2 + 20 * geo[s, 2])
                path = _dp(text, len(r["prims"]), r["spans"], cost_of)
                if path is None:
                    n_fail += 1
                    continue
                for k, s in enumerate(path):
                    i, j = r["spans"][s]
                    a, b = r["prims"][i][0], r["prims"][j - 1][1]
                    f = char_features(S[a:b])
                    f.update(writer=writer, page=page, line=r["line"], pos=k, ch=text[k], kind=kinds[k], H=r["H"],
                             n_chars=len(text), strokes=(a, b), logp=float(lp[s, lab[k]]) if lab[k] >= 0 else np.nan,
                             top1=bool(lab[k] >= 0 and top[s] == lab[k]), split=p["split"])
                    rows.append(f)
            if n_p % 200 == 0:
                print(f"{n_p}/{len(pages)} pages, {len(rows)} chars, {n_fail}/{n_lines} lines failed, "
                      f"{time.time() - t0:.0f}s", flush=True)
    pickle.dump(rows, open(args.out_chars, "wb"))
    t1 = np.array([r["top1"] for r in rows])
    kd = np.array([r["kind"] for r in rows])
    print(f"{len(rows)} characters, {n_fail}/{n_lines} lines failed -> {args.out_chars}")
    for k in ("cjk", "digit", "latin", "punct"):
        print(f"  {k}: {np.sum(kd == k)} chars, recogniser top-1 agrees with transcript {t1[kd == k].mean():.3f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["parse", "stats", "segment", "show", "align"])
    ap.add_argument("--recog", default="runs/b2/recog.pt")
    ap.add_argument("--raw-glob", default=f"{RAW}/*/*.wptt")
    ap.add_argument("--pages", default=PAGES)
    ap.add_argument("--max-merge", type=int, default=8)
    ap.add_argument("--w-geo", type=float, default=0.3)
    ap.add_argument("--limit", type=int, default=0, help="only this many random pages")
    ap.add_argument("--out-chars", default="data/casia_text/chars_aligned.pkl")
    ap.add_argument("--procs", type=int, default=16)
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="runs/b2/segment_check.png")
    ap.add_argument("--chars", default=CHARS, help="for show")
    args = ap.parse_args()
    {"parse": parse, "stats": stats, "segment": segment, "show": show, "align": align}[args.cmd](args)


if __name__ == "__main__":
    main()
