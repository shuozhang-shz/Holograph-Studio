"""Operator names the person writes joined: cos, sin, tan.

The character harvest (p3.homework) cuts a row into single characters with a single-character
recogniser. A word written in one pen stroke like "cos" never splits into c, o, s that way, and
c/o/s alone look like C/O/S/0/5 to the recogniser, so the person's c, o and s never get
harvested and the formula writer had to draw \\cos from SDT letters (which looked like "COS").

Word spotting instead: in every row, take small, wide groups of strokes (lower-case height,
1.3-5x as wide as tall), cut each group into three parts at two vertical lines (a grid of cut
positions; a joined stroke is cut where it crosses), and read each part with the recogniser,
pooling lookalike classes (c = c|C|(, o = o|O|0, s = s|S|5). A group is the word when every part
is its letter (pooled probabilities: geometric mean >= --need, each >= 0.1; the recogniser
reads a joined o weakly) and the whole group does not read as a Chinese
character. The best cut gives the three letters as samples too.

  python -m p3.words --name me_auto      # adds gen["words"] and missing c/o/s... to data/p3/<name>/gen.pkl
                                         # -> runs/p5/<name>/words.png (every found word, to check by eye)
"""
import argparse
import os
import pickle
from collections import defaultdict

import numpy as np

WORDS = {"cos": ("cC(", "oO0", "sS5"), "sin": ("sS5", "i", "n"), "tan": ("t+", "a", "n")}


def cut3(strokes, xa, xb):
    """Split strokes into the parts left of xa, between, right of xb (runs of points; a stroke
    that crosses a cut is cut there)."""
    parts = ([], [], [])
    for s in strokes:
        b = np.digitize(s[:, 0], [xa, xb])
        start = 0
        for k in range(1, len(s) + 1):
            if k == len(s) or b[k] != b[start]:
                if k - start >= 2:
                    parts[b[start]].append(s[start:k])
                start = k
    return parts


def spot(pages, recog, need=0.4, max_prims=3, step=0.05):
    import torch
    import torch.nn.functional as F
    from bench.b1_cross import render
    from bench.b2_pot import load_recog
    from bench.b2_text import fine_primitives
    from p3.homework import rows_of
    model, cls = load_recog(recog)
    classes = sorted(cls, key=cls.get)
    sets = {w: [[cls[c] for c in L if c in cls] for L in letters] for w, letters in WORDS.items()}
    cjk = np.array(["一" <= c <= "鿿" for c in classes])
    found = defaultdict(list)
    for pi, page in enumerate(pages):
        for r, S in sorted(rows_of(page).items()):
            if len(S) < 3:
                continue
            ys = np.concatenate([s[:, 1] for s in S])
            H = 0.8 * (np.percentile(ys, 97) - np.percentile(ys, 3))
            Pm = fine_primitives(S, H)
            groups = []
            for i in range(len(Pm)):
                for j in range(i + 1, min(len(Pm), i + max_prims) + 1):
                    a, b = Pm[i][0], Pm[j - 1][1]
                    G = S[a:b]
                    P = np.concatenate(G)
                    x0, y0 = P.min(0)
                    x1, y1 = P.max(0)
                    w, h = x1 - x0, y1 - y0
                    if not (0.25 * H <= h <= 0.9 * H and 1.3 * h <= w <= 5 * h and w <= 2.4 * H):
                        continue
                    groups.append((i, j, a, b, G, x0, w))
            if not groups:
                continue
            imgs, index = [], []
            for gi, (i, j, a, b, G, x0, w) in enumerate(groups):
                imgs.append(render(G))
                index.append((gi, "whole", None))
                for ca in np.arange(0.2, 0.5 + 1e-9, step):
                    for cb in np.arange(ca + 0.2, 0.82, step):
                        parts = cut3(G, x0 + ca * w, x0 + cb * w)
                        if any(not p for p in parts):
                            continue
                        for k, p in enumerate(parts):
                            imgs.append(render(p))
                            index.append((gi, (round(ca, 2), round(cb, 2)), k))
            with torch.no_grad():
                x = torch.from_numpy(np.stack(imgs).astype(np.uint8)).cuda()
                pr = torch.cat([F.softmax(model(x[t:t + 4096]).float(), 1) for t in range(0, len(x), 4096)]).cpu().numpy()
            per = defaultdict(dict)
            whole = {}
            for (gi, cut, k), p in zip(index, pr):
                if cut == "whole":
                    whole[gi] = p
                else:
                    per[(gi, cut)][k] = p
            best = []
            for (gi, cut), ps in per.items():
                if len(ps) < 3 or whole[gi][cjk].max() >= 0.5:
                    continue
                for word, L in sets.items():
                    q = [float(ps[k][L[k]].sum()) for k in range(3)]
                    if np.exp(np.mean(np.log(np.maximum(q, 1e-9)))) >= need and min(q) >= 0.1:
                        best.append((float(np.sum(np.log(q))), gi, cut, word, q))
            best.sort(key=lambda t: -t[0])
            used = set()
            for score, gi, cut, word, q in best:
                i, j, a, b, G, x0, w = groups[gi]
                if any(t in used for t in range(i, j)):
                    continue
                used.update(range(i, j))
                parts = cut3(G, x0 + cut[0] * w, x0 + cut[1] * w)
                found[word].append({"strokes": [s.copy() for s in G], "letters": [[s.copy() for s in p] for p in parts],
                                    "p": q, "score": score, "file": page["file"], "page": page["page"], "row": r})
        if pi % 25 == 0:
            print(f"{pi + 1}/{len(pages)} pages: " + ", ".join(f"{w} {len(v)}" for w, v in found.items()), flush=True)
    return dict(found)


def sheet(found, out, per_word=24):
    from PIL import Image
    from bench.b1_cross import render
    rows = []
    for w, v in sorted(found.items()):
        v = sorted(v, key=lambda d: -d["score"])[:per_word]
        tiles = [render(d["strokes"], size=96) for d in v] + [np.full((96, 96), 255, np.uint8)] * (per_word - len(v))
        rows.append(np.concatenate(tiles, 1))
    if rows:
        Image.fromarray(np.concatenate(rows, 0)).save(out)


def add_to_gen(name, found, min_words=3, letter_p=0.6):
    """gen["words"]: {word: [strokes]} for the formula writer; the letters cut from the words
    become the person's own c, o, s, ... where the harvest found none."""
    gp = f"data/p3/{name}/gen.pkl"
    gen = pickle.load(open(gp, "rb"))
    gen["words"] = {w: [d["strokes"] for d in sorted(v, key=lambda d: -d["score"])]
                    for w, v in found.items() if len(v) >= min_words}
    added = defaultdict(int)
    for w, v in found.items():
        if len(v) < min_words:
            continue
        for d in v:
            for c, p, q in zip(w, d["letters"], d["p"]):
                if q < letter_p:                    # a loose cut carries a neighbour's stroke along
                    continue
                if c in gen["own_warp"] and added[c] == 0:
                    continue                        # the person's harvested samples stay
                gen["own_warp"].setdefault(c, []).append(p)
                added[c] += 1
    pickle.dump(gen, open(gp, "wb"))
    return {w: len(v) for w, v in gen["words"].items()}, dict(added)


ONES, ZEROS = "1lI|", "0oO\u25cb\u3002"     # the person's 0 is also read as a circle or a full stop


def context_digits(pages, recog, need=0.7):
    """The person's 1 and 0, which the recogniser reads as l/I and o (a plain vertical stroke and
    a ring): on the harvest's own segmentation of each row (p3.homework.row_path), a span is a 1
    (a 0) when its pooled probability over 1|l|I|| (0|o|O) is >= need, its shape fits (a 1 is a
    near-vertical stroke; a 0 is a ring 0.4-1.3 as wide as tall), and a neighbouring span is a
    confident digit 2-9, a decimal point, or another such 1/0 -- numbers, not words."""
    from argparse import Namespace
    from bench.b2_pot import load_recog
    from p3.homework import row_path, rows_of
    model, cls = load_recog(recog)
    classes = sorted(cls, key=cls.get)
    kinds = ("cjk", "digit", "latin", "punct")

    def kind_of(c):
        if "\u4e00" <= c <= "\u9fff":
            return "cjk"
        if c.isascii() and c.isdigit():
            return "digit"
        if c.isascii() and c.isalpha():
            return "latin"
        return "punct"
    cls_kind = np.array([kinds.index(kind_of(c)) for c in classes])
    one_i = [cls[c] for c in ONES if c in cls]
    zero_i = [cls[c] for c in ZEROS if c in cls]
    args = Namespace(max_merge=8, w_geo=0.3, char_cost=1.0)
    out = {"1": [], "0": []}
    for pi, page in enumerate(pages):
        for r, S in sorted(rows_of(page).items()):
            if len(S) < 2:
                continue
            rp = row_path(S, model, cls_kind, kinds, args)
            if rp is None:
                continue
            path, rr, best, lp = rp
            info = []
            for s in path:
                pr = np.exp(lp[s])
                i, j = rr["spans"][s]
                a, b = rr["prims"][i][0], rr["prims"][j - 1][1]
                G = S[a:b]
                P = np.concatenate(G)
                w, h = np.ptp(P[:, 0]), np.ptp(P[:, 1])
                c, p = classes[best[s]], float(pr[best[s]])
                g = G[0]
                d = g[-1] - g[0]
                bow = np.abs(np.cross(d, g - g[0])).max() / max(np.hypot(*d), 1e-6)   # off the chord
                is1 = (pr[one_i].sum() >= need and len(G) == 1 and h > 3 * max(w, 1e-6)
                       and bow <= 0.06 * h)                                         # not a ( or )
                is0 = (pr[zero_i].sum() >= need and 0.4 * h <= w <= 1.3 * h
                       and h >= 0.35 * rr["H"])                                     # not a full stop
                firm = (c in "23456789" and p >= 0.7) or (c in ".," and p >= 0.6 and h < 0.3 * rr["H"])
                info.append((G, is1, is0, firm, float(max(pr[one_i].sum(), pr[zero_i].sum()))))
            for k, (G, is1, is0, firm, q) in enumerate(info):
                if not (is1 or is0):
                    continue
                nb = [info[t] for t in (k - 1, k + 1) if 0 <= t < len(info)]
                if any(n[3] or n[1] or n[2] for n in nb) and any(n[3] for n in info):
                    out["1" if is1 else "0"].append({"strokes": [g.copy() for g in G], "p": q,
                                                     "file": page["file"], "page": page["page"], "row": r})
        if pi % 50 == 0:
            print(f"{pi + 1}/{len(pages)} pages: 1 {len(out['1'])}, 0 {len(out['0'])}", flush=True)
    return out


def add_digits_to_gen(name, digits, min_n=3, o_from_zero=5):
    """The context 1s and 0s become the person's own 1 and 0 (replacing model-drawn ones); a
    letter o with fewer than o_from_zero own samples borrows the person's 0 (same ring)."""
    gp = f"data/p3/{name}/gen.pkl"
    gen = pickle.load(open(gp, "rb"))
    got = {}
    for c in "10":
        v = [d["strokes"] for d in sorted(digits[c], key=lambda d: -d["p"])]
        if len(v) >= min_n:
            gen["own_warp"][c] = v
            got[c] = len(v)
    # their height next to the person's other digits (3-8; 2 is often a superscript): a round 0 is
    # written smaller than a digit box, and drawing it box-high makes it overlap its neighbours
    chars = pickle.load(open(f"data/p3/{name}/chars.pkl", "rb"))
    hs = [np.ptp(np.concatenate(g["strokes"])[:, 1]) for c in "345678" for g in chars.get(c, [])]
    if len(hs) >= 20:
        ref = float(np.median(hs))
        gen["label_scale"] = {c: float(np.clip(np.median([np.ptp(np.concatenate(d["strokes"])[:, 1]) for d in digits[c]]) / ref,
                                               0.7, 1.15)) for c in "10" if got.get(c)}
        got["scale"] = {c: round(v, 2) for c, v in gen["label_scale"].items()}
    if got.get("0") and len(gen["own_warp"].get("o", [])) < o_from_zero:
        gen["own_warp"]["o"] = list(gen["own_warp"].get("o", [])) + gen["own_warp"]["0"][:30]
        got["o<-0"] = min(30, got["0"])
    pickle.dump(gen, open(gp, "wb"))
    return got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--recog", default="runs/b2/recog.pt")
    ap.add_argument("--need", type=float, default=0.4)
    ap.add_argument("--pages", type=int, default=0, help="only the first N pages (a quick look)")
    ap.add_argument("--dry", action="store_true", help="do not change gen.pkl")
    ap.add_argument("--digits", action="store_true", help="only the context 1/0 step")
    a = ap.parse_args()
    pages = pickle.load(open(f"data/p3/{a.name}/pages.pkl", "rb"))
    if a.pages:
        pages = pages[:a.pages]
    if a.digits:
        dg = context_digits(pages, a.recog)
        pickle.dump(dg, open(f"data/p3/{a.name}/digits_ctx.pkl", "wb"))
        sheet({k: [dict(d, score=d["p"]) for d in v] for k, v in dg.items()}, f"runs/p5/{a.name}/digits_ctx.png", 30)
        print({k: len(v) for k, v in dg.items()})
        if not a.dry:
            print("gen digits:", add_digits_to_gen(a.name, dg))
        return
    found = spot(pages, a.recog, a.need)
    os.makedirs(f"runs/p5/{a.name}", exist_ok=True)
    sheet(found, f"runs/p5/{a.name}/words.png")
    pickle.dump(found, open(f"data/p3/{a.name}/words.pkl", "wb"))
    print({w: len(v) for w, v in found.items()})
    if not a.dry:
        print("gen words / added letters:", add_to_gen(a.name, found))


if __name__ == "__main__":
    main()
