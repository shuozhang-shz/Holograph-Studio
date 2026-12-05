"""P3 demo for glyph-sheet users (CPU, project .venv for matplotlib):

  lines   each held-out line (never seen by generation) three ways, same pen and scale:
          real (the user's own strokes), mine (generated from the user's sheet), other (generated
          from another sheet user's kit)
  pages   P3 pages plus formula scenes from P2, written from the user's sheet

  python -m p3.demo render --users me C010      # -> runs/p3/demo/<user>_*.jpg, demo.json
  python -m p3.demo html                         # -> runs/p3/demo/p3_showcase.html (local only)
"""
import argparse
import base64
import json
import os
import pickle
import shutil
from collections import OrderedDict

import numpy as np

from bench.b2_consistency import reliable
from p3.sheet import HELD_LINES, KIT_LINES

OUT = "runs/p3/demo"
P3_PAGES = OrderedDict([
    ("review", ("复习笔记：泰勒公式", [
        ("line", "泰勒公式：当 $x \\to 0$ 时，", 0.0),
        ("line", "$e^{x} = 1 + x + \\frac{x^{2}}{2} + o(x^{2})$", 1.6),
        ("line", "$\\sin x = x - \\frac{x^{3}}{6} + o(x^{3})$", 1.6),
        ("line", "例：$\\lim_{x \\to 0} \\frac{e^{x} - 1 - x}{x^{2}} = \\frac{1}{2}$。", 0.0),
        ("line", "注意 $\\int_{0}^{\\pi} \\sin x dx = 2$，不是 0。", 0.0),
        ("line", "求和：$\\sum_{k=1}^{n} k = \\frac{n(n+1)}{2}$", 0.0),
    ])),
    ("budget", ("本月开销", [
        ("line", "午饭 18.5 元，咖啡 12 元，合计 30.5 元。", 0.0),
        ("line", "本月预算 1500 元，已用 62%。", 0.0),
        ("line", "打车 (3 次)：25 × 3 = 75 元", 0.0),
        ("line", "房租 2400 / 2 = 1200 元，每人一半。", 0.0),
    ])),
])
SCENES = ["calculus", "physics", "stats", "matrix"]
# Extra random variation that brings generated rows to the irregularity of the user's homework
# rows (p3.irregular; real vs generated before: size cv 0.18 vs 0.09, bottom sd 0.084 vs 0.038 Hc,
# gap cv 0.54 vs 0.34, gap mean 0.29 vs 0.37 Hc, row tilt -0.65 vs 0 deg, row start sd 1.4 vs 0.07 Hc)
# Fractions and formula glyphs as loose as the user's (p3.fractions on 1,201 homework fractions:
# numerator/denominator centre offset sd 0.17/0.15 of the bar vs 0.05/0.10 generated; gap to the bar
# 0.33 of the part's height vs 0.45/0.59; bar tilt -1.7 +- 3.3 deg vs 0)
LOOSE = {"off_sd": 0.13, "gap_mean": 0.38, "gap_sd": 0.15, "bar_tilt_mean": -1.7, "bar_tilt_sd": 2.5,
         "bar_end_sd": 0.08, "glyph_pos_sd": 0.035, "glyph_size_sd": 0.08,
         # scripts, roots, matrices (p3.formula_loose medians, homework vs generated before):
         # sup size 0.52 vs 0.64 of the base, gap 0.14 vs 0.07; sub size 0.44 vs 0.53, drop -0.03 vs -0.26,
         # gap 0.12 vs 0.0; root tick 0.30 vs 0.72 of its height, bar +4.9 vs 0.9 deg, height 1.35 vs 1.88
         # x content; matrix cell sd 0.048 vs 0.016 of the column pitch, 0.030 vs 0.021 of the row pitch
         "sup": {"scale": 0.82, "scale_sd": 0.15, "raise": 0.88, "raise_sd": 0.20, "gap": 0.14, "gap_sd": 0.08},
         "sub": {"scale": 0.83, "scale_sd": 0.15, "raise": -0.05, "raise_sd": 0.12, "gap": 0.12, "gap_sd": 0.08},
         "root_h": 0.76, "root_clear": 0.28, "root_over": 0.08, "root_tick": 0.30, "root_tilt": 4.9, "cell_dx_sd": 0.065, "cell_dy_sd": 0.03}
IRREG = {"size_sd": 0.15, "base_sd": 0.075, "gap_sd": 0.42, "gap_scale": 0.70,
         "tilt_mean": -1.0, "tilt_sd": 0.6, "start_sd": 1.5}


def p3_chars():
    s = set("".join(KIT_LINES + HELD_LINES))
    for _, blocks in P3_PAGES.values():
        for b in blocks:
            if b[0] == "line":
                s |= set(b[1])
    return s


def writable(page, text):
    """text without the characters no glyph source has (CASIA lines hold some punctuation, e.g. ")."""
    ok = []
    for ch in text:
        try:
            if ch != " " and "$" not in text:
                page.src.sample(ch)
            ok.append(ch)
        except KeyError:
            pass
    return "".join(ok)


def merged_style(sheet, hw):
    """The sheet's page-style vector with the homework's: Chinese features from the homework
    (hundreds of rows), digit features weighted by how many samples each source has."""
    st = dict(sheet)
    hs = hw["style"]
    for k in ("gap_cjk", "slant_cjk", "aspect_cjk"):
        if hs.get(f"n_{k}", 0) >= 20 and np.isfinite(hs[k]):
            st[k] = hs[k]
    for k in ("rel_h_digit", "base_off_digit", "gap_digit", "slant_digit", "aspect_digit"):
        a, na = sheet.get(f"raw_{k}", np.nan), sheet.get(f"n_{k}", 0)
        b, nb = hs.get(f"raw_{k}", np.nan), hs.get(f"n_{k}", 0)
        if na and nb and np.isfinite(a) and np.isfinite(b):
            st[k] = (na * a + nb * b) / (na + nb)
    return st


class Ctx:
    def __init__(self):
        from p1.formula import hand_layout
        from p2.demo import load_mw
        hand_layout(0.7, 1.0, 1.0)
        self.users = pickle.load(open("data/p3/users.pkl", "rb"))
        self.gen = pickle.load(open("data/p3/gen.pkl", "rb"))
        self.mw = load_mw()
        self.default = pickle.load(open("data/p1/mw_symbols_all.pkl", "rb"))
        self.hw = {}
        if os.path.exists("data/p3/me/hw_style.pkl") and "me" in self.users:
            self.hw["me"] = pickle.load(open("data/p3/me/hw_style.pkl", "rb"))
            u = dict(self.users["me"])
            u["style"] = merged_style(u["style"], self.hw["me"])
            self.users["me"] = u

    def page(self, w, seed, paper=None):
        from p1.formula import Writer
        from p2.demo import new_page
        from p2.pools import user_pool
        u, g = self.users[w], self.gen[w]
        page = new_page(u, g, self.mw, "p2", seed)
        page.math = Writer(user_pool(self.default, g["own_warp"], u["kit_digits"], g["en"], ops=g.get("ops_latex")),
                           seed=seed, slant=0.0, synth_root=True)
        if paper:
            habits = {}
            if w in self.hw:
                pp = self.hw[w]["paper"]
                habits = {"hc_over_spacing": pp["hc_over_spacing"], "bottom_above_rule": pp["bottom_above_rule"],
                          "start_offset_mm": pp["start_offset_mm"]}
            page.set_paper(paper, **habits)
        if w in self.hw:
            page.irreg = IRREG
            page.math.loose = LOOSE
        return page


def render(args):
    from p1.page import EM, Page, Pen
    from p2.demo import crop_ink
    from p2.page import CJK_BOTTOM, HC
    from p2.scenes import SCENES as P2_SCENES, build
    ctx = Ctx()
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, "_tmp.png")
    mp = os.path.join(OUT, "demo.json")
    meta = json.load(open(mp)) if os.path.exists(mp) else {}
    names = [w for w in ctx.users if w in ctx.gen]
    for w in args.users:
        u = ctx.users[w]
        others = [o for o in names if o != w]
        e = {"sim": w != "me" and w.startswith("C"), "lines": [], "pages": [], "summary": args.summary.get(w, "")}
        shutil.copy(f"runs/p3/check_{w}.png", os.path.join(OUT, f"{w}_check.png"))
        e["check"] = f"{w}_check.png"
        for i, (text, S) in enumerate(u["lines"]["ho"]):
            rows = [r for r in u["held_rows"] if r["line"] == i]
            zh = [r for r in rows if r["kind"] == "cjk" and reliable(r)]
            if len(zh) < 3:
                continue
            Hc = float(np.median([r["h"] for r in zh]))
            base = float(np.median([r["y1"] for r in zh]))
            pg = Page(None, Pen(4.0, 1), 1, slant=0.0)
            s = HC * EM / Hc
            x_min = min(t[:, 0].min() for t in S)
            rr = np.random.default_rng(i)
            for t in S:
                pg.pen.stroke((t - [x_min, base]) * s + [300, 600 + CJK_BOTTOM * EM], dark=rr.uniform(0.88, 1.0))
            item = {"text": text}
            pg.render(tmp, 1)
            item["real"] = {"file": f"{w}_ho{i}_real.png", "size": crop_ink(tmp, os.path.join(OUT, f"{w}_ho{i}_real.png"), scale=0.5)}
            for cond, who in (("mine", w), ("other", others[(i + len(w)) % len(others)] if others else None)):
                if who is None:
                    continue
                page = ctx.page(who, seed=100 + i)
                page.write(writable(page, text), 300, 600, EM)
                page.render(tmp, 1)
                f = f"{w}_ho{i}_{cond}.png"
                item[cond] = {"file": f, "size": crop_ink(tmp, os.path.join(OUT, f), scale=0.5), "who": who}
            e["lines"].append(item)
        pages = [(n, t, b) for n, (t, b) in P3_PAGES.items()] + [(n, *P2_SCENES[n]) for n in SCENES]
        papers = ["ruled_cream", "ruled_blue", "ruled_cream", "grid", "ruled_cream", None]
        if w in ctx.hw and os.path.exists("data/p3/me/hw_pages.pkl"):
            e["real_page"] = real_homework_page(w, tmp)
        for k, (name, title, blocks) in enumerate(pages):
            page = ctx.page(w, seed=7 + k, paper=papers[k % len(papers)])
            try:
                build(page, blocks)
            except (KeyError, ValueError) as ex:
                print(w, name, "skipped:", ex)
                continue
            page.render(tmp, k)
            f = f"{w}_page_{name}.jpg"
            e["pages"].append({"name": name, "title": title + {"ruled_cream": "（你的横线本）", "ruled_blue": "（作业本）",
                                                               "grid": "（方格纸）"}.get(papers[k % len(papers)], ""), "file": f,
                               "size": crop_ink(tmp, os.path.join(OUT, f), scale=0.5, full_width=True)})
        meta[w] = e
        print(w, len(e["lines"]), "held-out lines,", len(e["pages"]), "pages", flush=True)
    json.dump(meta, open(mp, "w"), ensure_ascii=False, indent=1)
    if os.path.exists(tmp):
        os.remove(tmp)


def real_homework_page(w, tmp, pick=("概统3 2.pdf", 1)):
    """One real homework page redrawn with the same pen on the same paper, for comparison."""
    from p1.page import DPI, Page, Pen
    from p2.demo import crop_ink
    pages = pickle.load(open("data/p3/me/hw_pages.pkl", "rb"))
    pg = [p for p in pages if (p["file"], p["page"]) == pick][0]
    page = Page(None, Pen(4.0, 3), 3, slant=0.0)
    from p1.page import PAPERS
    page.paper = PAPERS["ruled_cream"]
    mm = DPI / 25.4
    rr = np.random.default_rng(3)
    for s in pg["strokes"]:
        page.pen.stroke(np.asarray(s) * mm, dark=rr.uniform(0.88, 1.0))
    page.render(tmp, 3)
    f = f"{w}_real_homework.jpg"
    return {"file": f, "size": crop_ink(tmp, os.path.join(OUT, f), scale=0.5, full_width=True),
            "title": "你的一页真实作业（同一支笔重画）"}


def html(args):
    meta = json.load(open(os.path.join(OUT, "demo.json")))

    def img(f):
        ext = f.rsplit(".", 1)[1]
        mime = {"jpg": "image/jpeg", "png": "image/png"}[ext]
        return f"data:{mime};base64," + base64.b64encode(open(os.path.join(OUT, f), "rb").read()).decode()
    data = {}
    for w, e in meta.items():
        d = dict(e)
        d["check"] = img(e["check"])
        d["lines"] = [{"text": it["text"], **{c: {**it[c], "src": img(it[c]["file"])} for c in ("real", "mine", "other") if c in it}}
                      for it in e["lines"]]
        d["pages"] = ([{**e["real_page"], "src": img(e["real_page"]["file"])}] if e.get("real_page") else []) + \
            [{**p, "src": img(p["file"])} for p in e["pages"]]
        data[w] = d
    tpl = open(os.path.join(os.path.dirname(__file__), "demo_template.html"), encoding="utf-8").read()
    out = os.path.join(OUT, "p3_showcase.html")
    open(out, "w", encoding="utf-8").write(tpl.replace("/*DATA*/", "const DATA = " + json.dumps(data, ensure_ascii=False) + ";"))
    print("wrote", out, f"{os.path.getsize(out) / 1e6:.1f} MB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["render", "html"])
    ap.add_argument("--users", nargs="+", default=["me"])
    args = ap.parse_args()
    args.summary = {}
    {"render": render, "html": html}[args.cmd](args)


if __name__ == "__main__":
    main()
