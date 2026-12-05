"""P7: where does every glyph of university coursework get its handwriting from?

  python -m p7.inventory --name me_auto --mw 20000 --out runs/p7/inventory.json

Three sets of formulas, each written by the person's formula writer (TeX layout):
  checklist  p7.symbols: the symbols of each course area, one small formula each
  courses    every formula of tests/courses (and p3/samples)
  mathwriting a random sample of MathWriting training labels (how often symbols occur in practice)
Every glyph is put in one class:
  own        the person's own samples (harvested from their PDFs: digits, letters, operators, words)
  sdt        letters the SDT English model wrote in the person's style
  mw         a MathWriting sample (a consistent group chosen in P1)
  special    drawn by the writer from the pool's dots or one stroke (dots, ellipsis, roots, square ...)
  cjk        the person's Chinese characters (\\text{中文})
  compose    built from other samples of the pool (p7.compose)
  alias      the plain letter for a font variant the pool has no sample of (\\mathcal{L} -> L)
  fallback   the font's skeleton with a hand tremor (p7.compose, last resort)
  missing    nothing
Pass line (plan P7): own + sdt + mw + special + cjk + compose >= 99% of the glyphs.
"""
import argparse
import collections
import json
import os
import random


def classify(src, own_labels, sdt_labels):
    if src == "missing":
        return "missing"
    kind, _, lab = src.partition(":")
    if kind == "pool":
        if lab.startswith("fb:"):
            return "cjk"
        if lab.startswith("word:") or lab in own_labels:
            return "own"
        if lab in sdt_labels:
            return "sdt"
        return "mw"
    if kind == "fallback":
        return "fallback"
    if kind == "alias":
        return "alias"         # a plain letter standing in for \mathcal, \mathfrak, bold ...
    return kind           # special, compose


def run_set(w, fs, own_labels, sdt_labels, em=62.0):
    count = collections.Counter()
    per_sym = collections.defaultdict(collections.Counter)
    failed = []
    for f in fs:
        w.rng.seed(len(f))
        try:
            w.strokes(f, em=em)
        except Exception as e:
            failed.append((f, str(e)[:100]))
            continue
        for cp, src in w.last_src:
            c = classify(src, own_labels, sdt_labels)
            count[c] += 1
            per_sym[chr(cp)][c] += 1
    return count, per_sym, failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--mw", type=int, default=20000)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import glob
    import pickle
    import p1.formula
    from p1.eval_formulas import join
    from p3.write import Profile, doc_formulas
    from p6 import texmath
    from p6.doc import parse_file
    from p7.symbols import checklist
    p1.formula.ENGINE = "tex"
    prof = Profile(a.name, messy=(0.0, 0.0))
    page = prof.page(1, "ruled_cream")
    w = page.math
    g = prof.gen
    own_labels = set(g["own_warp"]) | set(g.get("ops_latex") or {}) | set("0123456789")
    sdt_labels = {c for c in g["en"] if c.isalpha()} - own_labels
    sets = {"checklist": [s for _, s in checklist()]}
    fs = set()
    for d in glob.glob("tests/courses/*.md") + glob.glob("p3/samples/*.md"):
        fs |= set(doc_formulas(parse_file(d)[0]))
    sets["courses"] = sorted(fs)
    data = pickle.load(open("data/mw_graves.pkl", "rb"))
    vocab = data["vocab"]
    sets["mathwriting"] = [join([vocab[t] for t in ids]) for ids, _ in random.Random(7).sample(data["train"], a.mw)]
    res = {}
    for name, fs in sets.items():
        texmath.prefetch(fs)
        bad = [f for f in fs if "error" in texmath.default().entry(f)]
        count, per_sym, failed = run_set(w, [f for f in fs if f not in bad], own_labels, sdt_labels)
        tot = sum(count.values())
        real = sum(count[k] for k in ("own", "sdt", "mw", "special", "cjk", "compose", "alias"))
        gaps = {s: dict(c) for s, c in per_sym.items() if c["missing"] or c["fallback"]}
        res[name] = {"formulas": len(fs), "tex_errors": len(bad), "writer_failed": len(failed),
                     "glyphs": tot, "classes": dict(count), "real_share": real / max(tot, 1),
                     "gaps": dict(sorted(gaps.items(), key=lambda kv: -sum(kv[1].values()))),
                     "tex_error_examples": bad[:20], "failed_examples": failed[:10]}
        print(f"{name}: {len(fs)} formulas ({len(bad)} TeX errors, {len(failed)} writer failures), {tot} glyphs, "
              f"real {100 * real / max(tot, 1):.2f}%  " + " ".join(f"{k} {v}" for k, v in count.most_common()), flush=True)
        print("   gaps:", " ".join(f"{s}({hex(ord(s))}):{sum(c.values())}" for s, c in list(res[name]["gaps"].items())[:60]), flush=True)
        if bad:
            print("   TeX errors e.g.:", bad[:6], flush=True)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(res, open(a.out, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
