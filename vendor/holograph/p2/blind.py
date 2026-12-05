"""P2 blind test material: real held-out lines of the 60 simulated users against generated ones.

For each user, two spans of 9-14 characters from two different held-out lines (never in the kit),
chosen to contain digits (p2.demo.find_span). Each span is drawn four ways, all with the same pen
and at the same scale (median Chinese height of the real line = the page's Chinese height):

  real      the user's own strokes
  p2        generated from the user's kit (glyph layer + page-style vector + digit warp)
  p1v3      the old pipeline (the user's SDT Chinese, MathWriting digits)
  mismatch  the user's own strokes with every digit replaced by another user's real digit of the
            same class (height and bottom matched): a real "two hands" line, the positive control

  gen      (GPU)  SDT glyphs for the span characters      -> data/p2/blind_gen.pkl, blind_spans.pkl
  render   (CPU)  runs/p2/blind/*.png, blind.json
"""
import argparse
import json
import os
import pickle
from collections import defaultdict

import numpy as np

from p2.demo import find_span, is_cjk, load_mw, merged_gen, new_page

OUT = "runs/p2/blind"


def gen(args):
    import torch
    from bench.b1_cross import render
    from p2.generate import EN, SDT, USERS, ZH_CONTENT, filter_variants, load_sdt, run
    users = pickle.load(open(USERS, "rb"))
    gen_all = pickle.load(open("data/p2/gen.pkl", "rb"))
    zh_content = pickle.load(open(ZH_CONTENT, "rb"))
    en_content = pickle.load(open(f"{EN}/English_content.pkl", "rb"))
    rows = pickle.load(open("data/casia_comp/chars_aligned.pkl", "rb"))
    by_w = defaultdict(list)
    for r in rows:
        by_w[r["writer"]].append(r)
    spans = {}
    for w in sorted(users):
        a = find_span(by_w[w], set(users[w]["kit_pages"]), zh_content)
        b = find_span(by_w[w], set(users[w]["kit_pages"]), zh_content, skip_lines={(a["page"], a["line"])}) if a else None
        spans[w] = [s for s in (a, b) if s]
        print(w, [s["raw_text"] for s in spans[w]], flush=True)
    pickle.dump(spans, open("data/p2/blind_spans.pkl", "wb"))
    out = {}
    zh = load_sdt("configs/CHINESE_CASIA.yml", os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"))
    for w in sorted(users):
        need = sorted({c for s in spans[w] for c in s["text"] if is_cjk(c) and c in zh_content}
                      - {c for c, v in gen_all[w]["cjk"].items() if v})
        out[w] = {"cjk": {c: [] for c in need}, "en": {}}
        for v in range(args.variants):
            for a in range(0, len(need), 64):
                for c, s in run(zh, users[w]["zh_style"], zh_content, need[a:a + 64], 0.45, 120, seed=v).items():
                    out[w]["cjk"][c].append(s)
    print("Chinese done", flush=True)
    del zh
    torch.cuda.empty_cache()
    en = load_sdt("configs/English_CASIA.yml", "data/sdt_en/checkpoint-iter91999.pth")
    digits = list("0123456789")
    for w in sorted(users):
        u = users[w]
        dg = [render(s, width=1) for _, s in u["kit_digits"]] or [render(s, width=1) for s in u["held_zh"][:15]]
        style = np.stack([dg[i % len(dg)] for i in range(15)]).astype(np.uint8)
        out[w]["en"] = {c: [] for c in digits}
        for v in range(args.variants):
            for c, s in run(en, style, en_content, digits, 0.45, 120, seed=v).items():
                out[w]["en"][c].append(s)
    filter_variants(out, args.recog)
    pickle.dump(out, open("data/p2/blind_gen.pkl", "wb"))
    print("wrote data/p2/blind_gen.pkl")


def render(args):
    from p1.page import EM, Page, Pen
    from p2.demo import crop_ink
    from p2.page import CJK_BOTTOM, HC
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, "_tmp.png")
    users = pickle.load(open("data/p2/users.pkl", "rb"))
    gen_all = pickle.load(open("data/p2/gen.pkl", "rb"))
    gen_b = pickle.load(open("data/p2/blind_gen.pkl", "rb"))
    spans = pickle.load(open("data/p2/blind_spans.pkl", "rb"))
    pages = {(p["writer"], p["page"]): p for p in pickle.load(open("data/casia_comp/pages.pkl", "rb"))}
    mw = load_mw()
    rng = np.random.default_rng(0)
    donors = [w for w in sorted(users) if len(users[w]["held_digits"]) >= 3]
    meta = {}
    if args.only:                                   # re-render only these conditions, keep the rest
        meta = json.load(open(os.path.join(OUT, "blind.json")))

    def draw(strokes_list, sp, pen, seed):
        s = HC * EM / sp["Hc"]
        x_min = min(np.asarray(t)[:, 0].min() for t in strokes_list)
        r = np.random.default_rng(seed)
        for t in strokes_list:
            q = (np.asarray(t, np.float64)[:, :2] - [x_min, sp["base"]]) * s + [300, 600 + CJK_BOTTOM * EM]
            pen.stroke(q, dark=r.uniform(0.88, 1.0))

    def save(page, name):
        page.render(tmp, 1)
        return {"file": name, "size": crop_ink(tmp, os.path.join(OUT, name), scale=0.5)}

    for w in sorted(users):
        for i, sp in enumerate(spans[w]):
            if args.only:
                e = meta[f"{w}_{i}"]
                for m in args.only:
                    page = new_page(users[w], merged_gen(w, gen_all, gen_b), mw, m, seed=int(w[1:]) * 10 + i)
                    page.write(sp["text"], 300, 600, EM)
                    e[m] = save(page, f"{w}_{i}_{m}.png")
                continue
            p = pages[(w, sp["page"])]
            line = p["lines"][sp["line"]]["strokes"]
            real = [p["strokes"][t] for t in line[sp["a"]:sp["b"]]]
            e = {"user": w, "text": sp["text"]}
            pg = Page(None, Pen(4.0, 1), 1, slant=0.0)
            draw(real, sp, pg.pen, 1)
            e["real"] = save(pg, f"{w}_{i}_real.png")
            # mismatch: the same real line with another user's real digits
            donor = donors[(donors.index(w) + 1 + int(rng.integers(len(donors) - 1))) % len(donors)] if w in donors \
                else donors[int(rng.integers(len(donors)))]
            pool = defaultdict(list)
            for c, s in users[donor]["held_digits"] + users[donor]["kit_digits"]:
                pool[c].append(s)
            mixed = []
            for r in sp["rows"]:
                st = [p["strokes"][t] for t in line[r["strokes"][0]:r["strokes"][1]]]
                if r["kind"] == "digit":
                    cand = pool.get(r["ch"]) or [s for v in pool.values() for s in v]
                    d = [np.asarray(x, np.float64)[:, :2] for x in cand[int(rng.integers(len(cand)))]]
                    D = np.concatenate(d)
                    k = r["h"] / max(np.ptp(D[:, 1]), 1e-6)
                    st = [(x - [D[:, 0].min(), D[:, 1].max()]) * k + [r["x0"], r["y1"]] for x in d]
                mixed += st
            pg = Page(None, Pen(4.0, 1), 1, slant=0.0)
            draw(mixed, sp, pg.pen, 1)
            e["mismatch"] = save(pg, f"{w}_{i}_mismatch.png")
            e["donor"] = donor
            g = merged_gen(w, gen_all, gen_b)
            for m in ("p2", "p1v3"):
                page = new_page(users[w], g, mw, m, seed=int(w[1:]) * 10 + i)
                page.write(sp["text"], 300, 600, EM)
                e[m] = save(page, f"{w}_{i}_{m}.png")
            meta[f"{w}_{i}"] = e
        print(w, len(spans[w]), flush=True)
    os.remove(tmp)
    if os.path.exists(tmp + ".boxes.json"):
        os.remove(tmp + ".boxes.json")
    json.dump(meta, open(os.path.join(OUT, "blind.json"), "w"), indent=1, ensure_ascii=False, default=float)
    print("wrote", OUT, len(meta), "spans")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["gen", "render"])
    ap.add_argument("--variants", type=int, default=6)
    ap.add_argument("--recog", default="runs/b2/recog.pt")
    ap.add_argument("--only", nargs="*", choices=["p2", "p1v3"], help="render: redo only these generated conditions")
    args = ap.parse_args()
    {"gen": gen, "render": render}[args.cmd](args)


if __name__ == "__main__":
    main()
