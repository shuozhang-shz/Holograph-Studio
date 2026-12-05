"""P11: simulated collection sheets from CASIA writers, in the web sheet's export format, to test
the readers and the profile builder before real people fill the sheets in (the P3 approach).

A writer of CASIA-OLHWDB1.x (isolated characters, symbols) is also a writer of OLHWDB2.x (text
lines) under the same number, so every part comes from one person:
  zh       the sheet's number of Chinese characters (15 or 30), drawn from the writer's isolated
           characters (they did not write the sheet's exact ones: the item text is set to the
           character actually written, as in p3.simulate)
  dg en up op   the same character from the writer's isolated set; CASIA has no Greek and a few
           symbols are missing: those items stay empty, like a person who skipped them
  ln ho    the writer's text lines: ln prefers lines with digits; ho from other pages
  fm       empty (no handwritten formula lines in CASIA)

  python -m p11.simulate --sheet long_zh --writers 6 13 20      # GPU -> data/p11/export/sim_<sheet>_<writer>
"""
import argparse
import os
import pickle
from collections import defaultdict

import numpy as np

from p11.read import save
from p11.sheets import SHEETS
from p3.simulate import box_norm, doc, line_norm

CASIA_SYM = {"−": "-", "Σ": "∑"}


def load(writers):
    D = pickle.load(open("data/casia_pot/chars.pkl", "rb"))
    iso = {w: D["chars"][w] for w in writers}
    split = D["split"]
    del D
    pages = defaultdict(list)
    for p in pickle.load(open("data/casia_text/pages.pkl", "rb")):
        if int(p["writer"]) in iso:
            pages[int(p["writer"])].append(p)
    return iso, pages, split


def simulate(sheet, w, iso, pages, rng):
    S = SHEETS[sheet]
    by = defaultdict(list)
    for c, s in iso:
        if s:
            by[c].append([np.asarray(t, np.float64) for t in s])
    docs = {}
    for p in S["parts"]:
        if p["id"] == "zh":
            cand = [c for c in by if "一" <= c <= "鿿" and 3 <= len(by[c][0]) <= 14]
            pick = [cand[i] for i in rng.choice(len(cand), len(p["items"]), replace=False)]
            for i, c in enumerate(pick):
                docs[f"zh-{i}"] = doc(f"zh-{i}", "zh", "box", c, c, [box_norm(by[c][0], rng)])
        elif p["kind"] == "box":
            for i, (t, latex) in enumerate(p["items"]):
                v = by.get(CASIA_SYM.get(t, t), [])
                if not v:
                    continue
                k = [v[j % len(v)] for j in range(p["need"])]
                docs[f"{p['id']}-{i}"] = doc(f"{p['id']}-{i}", p["id"], "box", t, latex, [box_norm(s, rng) for s in k])
    # natural writing and held-out lines from the writer's text pages
    lines = []
    for pg in pages:
        for li, ln in enumerate(pg["lines"]):
            t = ln["text"]
            n_zh = sum("一" <= c <= "鿿" for c in t)
            if n_zh >= 6 and 10 <= len(t) <= 30 and ln["strokes"]:
                lines.append((sum(c.isdigit() for c in t), pg, li))
    rng.shuffle(lines)
    want = {p["id"]: len(p["items"]) for p in S["parts"] if p["id"] in ("ln", "ho")}
    used_pages = set()
    ln = sorted(lines, key=lambda x: -x[0])[:want.get("ln", 0)]
    used_pages = {id(x[1]) for x in ln}
    ho = [x for x in lines if id(x[1]) not in used_pages][:want.get("ho", 0)]
    for part, chosen in (("ln", ln), ("ho", ho)):
        for k, (_, pg, li) in enumerate(chosen):
            St = [np.asarray(pg["strokes"][t], np.float64) for t in pg["lines"][li]["strokes"]]
            docs[f"{part}-{k}"] = doc(f"{part}-{k}", part, "line", pg["lines"][li]["text"], None, [line_norm(St)])
    return docs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", required=True)
    ap.add_argument("--writers", nargs="+", type=int, required=True)
    a = ap.parse_args()
    iso, pages, split = load(a.writers)
    for w in a.writers:
        rng = np.random.default_rng(w)
        docs = simulate(a.sheet, w, iso[w], pages[w], rng)
        save(f"sim_{a.sheet}_{w}", a.sheet, docs, "sim", {"writer": w, "split": split.get(w)})


if __name__ == "__main__":
    main()
