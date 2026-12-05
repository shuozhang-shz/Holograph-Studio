"""P3 blind test for one sheet user (CPU, project .venv), one self-contained local page:

  part 1  find the real one: the user's real held-out line against the same text generated from
          their sheet (2 lines x 3 generations). Pass: near 50%.
  part 2  which looks more like your writing: the same sentence (mixed Chinese, digits, formulas)
          generated from the user's sheet and from another sheet user's, sides random.
          Pass: clearly above 50% (binomial test).
  part 3  rate 1-5 how much each of a few full pages looks like the user's own writing.

  python -m p3.blind --user me --n2 30     # -> runs/p3/blind/<user>/blind_test.html
"""
import argparse
import base64
import json
import os
import random

import numpy as np

from p3.demo import P3_PAGES, Ctx, writable

POOL_SCENES = ["calculus", "integral", "stats", "physics", "chemistry", "sequence", "notes", "answers", "geometry"]


def sentences():
    """Short lines (Chinese with digits and inline formulas, or display formulas) from the P2
    documents and scenes and the P3 pages."""
    from p2.demo import DOCS
    from p2.scenes import SCENES
    out = []
    for blocks in list(DOCS.values()) + [SCENES[n][1] for n in POOL_SCENES if n in SCENES] + [b for _, b in P3_PAGES.values()]:
        for b in blocks:
            if b[0] == "line" and 6 <= len(b[1]) <= 60:
                out.append(b[1])
    seen, uniq = set(), []
    for t in out:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    return uniq


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="me")
    ap.add_argument("--others", nargs="*", default=None)
    ap.add_argument("--n2", type=int, default=30)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    from p1.page import EM, Page, Pen
    from p2.demo import crop_ink
    from p2.page import CJK_BOTTOM, HC
    from bench.b2_consistency import reliable
    ctx = Ctx()
    w = args.user
    others = args.others or [o for o in ctx.users if o in ctx.gen and o != w and "@" not in o]
    out = os.path.join("runs/p3/blind", w)
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(out, "_tmp.png")
    rnd = random.Random(args.seed)
    imgs = {}

    def keep(page, name):
        page.render(tmp, 1)
        crop_ink(tmp, os.path.join(out, name), scale=0.5)
        imgs[name] = "data:image/png;base64," + base64.b64encode(open(os.path.join(out, name), "rb").read()).decode()
        return name

    def gen_line(who, text, seed):
        page = ctx.page(who, seed=seed)
        page.write(writable(page, text), 300, 600, EM)
        return page
    u = ctx.users[w]
    t1 = []
    for i, (text, S) in enumerate(u["lines"]["ho"]):
        zh = [r for r in u["held_rows"] if r["line"] == i and r["kind"] == "cjk" and reliable(r)]
        if len(zh) < 3:
            continue
        Hc, base = float(np.median([r["h"] for r in zh])), float(np.median([r["y1"] for r in zh]))
        pg = Page(None, Pen(4.0, 1), 1, slant=0.0)
        x_min = min(t[:, 0].min() for t in S)
        rr = np.random.default_rng(i)
        for t in S:
            pg.pen.stroke((t - [x_min, base]) * (HC * EM / Hc) + [300, 600 + CJK_BOTTOM * EM], dark=rr.uniform(0.88, 1.0))
        real = keep(pg, f"real{i}.png")
        for k in range(3):
            g = keep(gen_line(w, text, 200 + 10 * i + k), f"gen{i}_{k}.png")
            rf = rnd.random() < 0.5
            t1.append({"id": f"h{i}_{k}", "a": real if rf else g, "b": g if rf else real, "real": "a" if rf else "b"})
    rnd.shuffle(t1)
    pool = sentences()
    rnd.shuffle(pool)
    t2 = []
    for i, text in enumerate(pool[:args.n2]):
        o = others[i % len(others)]
        try:
            m = keep(gen_line(w, text, 300 + i), f"s{i}_mine.png")
            x = keep(gen_line(o, text, 300 + i), f"s{i}_other.png")
        except (KeyError, ValueError) as e:
            print("skip", text, e)
            continue
        mf = rnd.random() < 0.5
        t2.append({"id": f"s{i}", "other": o, "a": m if mf else x, "b": x if mf else m, "mine": "a" if mf else "b"})
    t3 = []
    for k, (name, (title, blocks)) in enumerate(P3_PAGES.items()):
        from p2.scenes import build
        page = ctx.page(w, seed=900 + k)
        build(page, blocks)
        page.render(tmp, k)
        f = f"page_{name}.jpg"
        crop_ink(tmp, os.path.join(out, f), scale=0.5, full_width=True)
        imgs[f] = "data:image/jpeg;base64," + base64.b64encode(open(os.path.join(out, f), "rb").read()).decode()
        t3.append({"id": name, "title": title, "f": f})
    data = {"user": w, "version": f"p3-blind-v1-{w}-seed{args.seed}", "t1": t1, "t2": t2, "t3": t3}
    tpl = open(os.path.join(os.path.dirname(__file__), "blind_template.html"), encoding="utf-8").read()
    html = tpl.replace("/*DATA*/", "const DATA = " + json.dumps(data, ensure_ascii=False) + ";\nconst IMG = " + json.dumps(imgs) + ";")
    path = os.path.join(out, "blind_test.html")
    open(path, "w", encoding="utf-8").write(html)
    if os.path.exists(tmp):
        os.remove(tmp)
    print("wrote", path, f"{os.path.getsize(path) / 1e6:.1f} MB; part 1 {len(t1)}, part 2 {len(t2)}, part 3 {len(t3)}")


if __name__ == "__main__":
    main()
