"""Simulated glyph-sheet exports from CASIA competition writers (C001-C060, unseen by every model),
in exactly the format the sheet page saves, so the P3 path (ingest -> generate -> pages) can be run
and checked before the user fills in the sheet.

The writers did not write the sheet's exact characters, so each part takes what they did write on
their kit pages (the same pages P2 uses as their kit):
  zh  15 reliable Chinese characters (the item text is set to the character actually written)
  dg  up to 2 of each digit; en: letters, op: the sheet's symbols, when they occur
  ln  2 kit-page lines with digits (the "natural writing"); ho: 2 lines of the held-out pages

  python -m p3.simulate --writers C010 C031 --out data/p3/export   # -> data/p3/export/<writer>/p3/*.json
"""
import argparse
import json
import os
import pickle
from collections import defaultdict

import numpy as np

from bench.b2_consistency import reliable
from p3.sheet import LETTERS, OPS, TEXT_CHAR

PAGES = "data/casia_comp/pages.pkl"
CHARS = "data/casia_comp/chars_aligned.pkl"


def box_norm(strokes, rng):
    """Box units (0..1): the glyph's larger side ~0.55 of the box, centred with a small jitter."""
    P = np.concatenate(strokes)
    lo, hi = P.min(0), P.max(0)
    k = rng.uniform(0.45, 0.65) / max((hi - lo).max(), 1e-6)
    c = (lo + hi) / 2
    off = 0.5 + rng.uniform(-0.05, 0.05, 2)
    return [((s - c) * k + off) for s in strokes]


def line_norm(strokes):
    """Pad-height units: the line's ink spans ~0.55 of the pad height."""
    P = np.concatenate(strokes)
    ys = P[:, 1]
    h = np.percentile(ys, 97) - np.percentile(ys, 3)
    k = 0.55 / max(h, 1e-6)
    x0, ymid = P[:, 0].min(), (np.percentile(ys, 97) + np.percentile(ys, 3)) / 2
    return [np.stack([(s[:, 0] - x0) * k + 0.2, (s[:, 1] - ymid) * k + 0.5], 1) for s in strokes]


def doc(key, part, kind, text, latex, strokes_list):
    samples = []
    for strokes in strokes_list:
        samples.append({"strokes": [[[round(float(x), 4), round(float(y), 4), 16 * i] for i, (x, y) in enumerate(s)]
                                    for s in strokes], "w": 400, "h": 400, "pointer": "sim", "at": 0})
    return {"key": key, "part": part, "kind": kind, "text": text, "latex": latex, "samples": samples}


def simulate(w, pages, rows, kit_pages, rng):
    def strokes_of(r):
        p = pages[(w, r["page"])]
        a, b = r["strokes"]
        return [np.asarray(s, np.float64) for s in [p["strokes"][t] for t in p["lines"][r["line"]]["strokes"][a:b]]]
    kit = [r for r in rows if r["page"] in kit_pages]
    held_p = sorted({r["page"] for r in rows} - set(kit_pages))
    docs = []
    zh = [r for r in kit if r["kind"] == "cjk" and reliable(r)]
    seen, pick = set(), []
    for i in rng.permutation(len(zh)):
        if zh[i]["ch"] not in seen:
            seen.add(zh[i]["ch"])
            pick.append(zh[i])
        if len(pick) == 15:
            break
    for i, r in enumerate(pick):
        docs.append(doc(f"zh-{i}", "zh", "box", r["ch"], r["ch"], [box_norm(strokes_of(r), rng)]))
    by = defaultdict(list)
    for r in kit:
        if r["kind"] in ("digit", "latin", "punct") and reliable(r):
            by[r["ch"]].append(r)
    for i, c in enumerate("0123456789"):
        rs = by.get(c, [])[:2]
        if rs:
            docs.append(doc(f"dg-{i}", "dg", "box", c, c, [box_norm(strokes_of(r), rng) for r in rs]))
    for i, c in enumerate(LETTERS):
        rs = by.get(c, [])[:1]
        if rs:
            docs.append(doc(f"en-{i}", "en", "box", c, c, [box_norm(strokes_of(r), rng) for r in rs]))
    for i, (c, latex) in enumerate(OPS):
        rs = by.get(TEXT_CHAR.get(c, c), [])[:1]
        if rs:
            docs.append(doc(f"op-{i}", "op", "box", c, latex, [box_norm(strokes_of(r), rng) for r in rs]))

    def line_docs(page_list, part, need_digits):
        cand = []
        for pn in page_list:
            p = pages[(w, pn)]
            for li, ln in enumerate(p["lines"]):
                t = ln["text"]
                n_zh = sum("一" <= c <= "鿿" for c in t)
                n_dg = sum(c.isdigit() and c.isascii() for c in t)
                if n_zh >= 6 and len(t) <= 40:
                    cand.append((-n_dg if need_digits else 0, pn, li))
        cand.sort()
        out = []
        for k, (_, pn, li) in enumerate(cand[:2]):
            p = pages[(w, pn)]
            S = [np.asarray(p["strokes"][t], np.float64) for t in p["lines"][li]["strokes"]]
            out.append(doc(f"{part}-{k}", part, "line", p["lines"][li]["text"], None, [line_norm(S)]))
        return out
    docs += line_docs(kit_pages, "ln", True)
    docs += line_docs(held_p, "ho", False)
    return docs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--writers", nargs="+", default=["C010", "C031"])
    ap.add_argument("--out", default="data/p3/export")
    args = ap.parse_args()
    pages = {(p["writer"], p["page"]): p for p in pickle.load(open(PAGES, "rb"))}
    by_w = defaultdict(list)
    for r in pickle.load(open(CHARS, "rb")):
        by_w[r["writer"]].append(r)
    users = pickle.load(open("data/p2/users.pkl", "rb"))
    if args.writers == ["all"]:
        args.writers = sorted(users)
    for w in args.writers:
        rng = np.random.default_rng(int(w[1:]))
        docs = simulate(w, pages, by_w[w], set(users[w]["kit_pages"]), rng)
        d = os.path.join(args.out, w, "p3")
        os.makedirs(d, exist_ok=True)
        for x in docs:
            json.dump(x, open(os.path.join(d, x["key"] + ".json"), "w"), ensure_ascii=False)
        parts = defaultdict(int)
        for x in docs:
            parts[x["part"]] += 1
        print(w, dict(parts), "->", d)


if __name__ == "__main__":
    main()
