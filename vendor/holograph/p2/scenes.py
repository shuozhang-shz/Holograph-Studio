"""P2 with real formulas: documents from the places handwritten maths appears (homework, exam
answers, lecture notes, physics and chemistry, proofs, answer sheets), written by the simulated
users. Lines mix Chinese with inline formulas ($...$, laid out by TeX via p1.formula), and
display formulas stand on their own lines (see p2.page.StylePage.line / place_math).

  check   (CPU) every scene in both modes for one user: lists missing characters or symbols
  gen     (GPU) SDT Chinese for the scene characters of the showcase users -> data/p2/scenes_gen.pkl
  render  (CPU) runs/p2/demo/scene_<name>_<user>_<mode>.jpg + scenes.json
  blind   (CPU) blind-test part 3: a user's real held-out Chinese line above a generated formula
          line, the formula by the same user (own), by another user (other) or by the old
          pipeline (p1v3)                                   -> runs/p2/blind/f_*.png, formula.json

Run with the project's .venv (matplotlib).
"""
import argparse
import json
import os
import pickle
import random
from collections import OrderedDict

import numpy as np

SCENES = OrderedDict([
    ("calculus", ("高数作业：极限与导数", [
        ("line", "1. 求极限 $\\lim_{x \\to 0} \\frac{\\sin x}{x}$。", 0.0),
        ("line", "解：由洛必达法则，", 0.0),
        ("line", "$\\lim_{x \\to 0} \\frac{\\sin x}{x} = \\lim_{x \\to 0} \\frac{\\cos x}{1} = 1$", 1.6),
        ("line", "2. 设 $f(x) = x^{3} - 3x^{2} + 2$，求 $f'(x)$ 及极值点。", 0.0),
        ("line", "解：$f'(x) = 3x^{2} - 6x = 3x(x-2)$，", 0.0),
        ("line", "令 $f'(x) = 0$ 得 $x_{1} = 0$，$x_{2} = 2$。", 0.0),
    ])),
    ("integral", ("定积分计算", [
        ("line", "3. 计算 $\\int_{0}^{1} x e^{x} dx$。", 0.0),
        ("line", "解：分部积分，", 0.0),
        ("line", "$\\int_{0}^{1} x e^{x} dx = [x e^{x}]_{0}^{1} - \\int_{0}^{1} e^{x} dx$", 1.6),
        ("line", "$= e - (e - 1) = 1$", 3.2),
    ])),
    ("matrix", ("线性代数：逆矩阵", [
        ("line", "例 2 设 $A = \\begin{pmatrix} 1 & 2 \\\\ 3 & 4 \\end{pmatrix}$，求 $A^{-1}$。", 0.0),
        ("line", "解：$\\det A = 1 \\times 4 - 2 \\times 3 = -2 \\neq 0$，故 $A$ 可逆，", 0.0),
        ("line", "$A^{-1} = \\frac{1}{\\det A} A^{*} = \\begin{pmatrix} -2 & 1 \\\\ 1.5 & -0.5 \\end{pmatrix}$", 1.6),
    ])),
    ("stats", ("概率统计：期望与方差", [
        ("line", "4. 设 $P\\{X=k\\} = \\frac{1}{4}$，$k = 1,2,3,4$，则", 0.0),
        ("line", "$E(X) = \\sum_{k=1}^{4} k \\cdot \\frac{1}{4} = \\frac{5}{2}$，", 1.6),
        ("line", "$D(X) = E(X^{2}) - [E(X)]^{2} = \\frac{15}{2} - \\frac{25}{4} = \\frac{5}{4}$。", 1.6),
    ])),
    ("physics", ("物理：单摆周期", [
        ("line", "小角度时 $\\sin\\theta \\approx \\theta$，回复力", 0.0),
        ("line", "$F = -mg\\sin\\theta \\approx -\\frac{mg}{l} x$，", 1.6),
        ("line", "所以 $\\omega = \\sqrt{\\frac{g}{l}}$，周期 $T = 2\\pi\\sqrt{\\frac{l}{g}}$。", 0.0),
        ("line", "代入 $l = 1.0$，$g = 9.8$ 得 $T \\approx 2.0$ s。", 0.0),
    ])),
    ("chemistry", ("化学：制取氧气", [
        ("line", "实验室制取氧气：", 0.0),
        ("line", "$2KMnO_{4} \\rightarrow K_{2}MnO_{4} + MnO_{2} + O_{2}$", 1.6),
        ("line", "$2H_{2}O_{2} \\rightarrow 2H_{2}O + O_{2}$", 1.6),
        ("line", "生成 $0.5$ mol 氧气需要 $H_{2}O_{2}$ 的质量为 $34$ g。", 0.0),
    ])),
    ("geometry", ("几何证明", [
        ("line", "已知：在三角形 $ABC$ 中，$AB = AC$，$AD \\perp BC$ 于 $D$。", 0.0),
        ("line", "求证：$\\angle BAD = \\angle CAD$。", 0.0),
        ("line", "证明：因为 $AD \\perp BC$，所以 $\\angle ADB = \\angle ADC = 90^{\\circ}$，", 0.0),
        ("line", "又 $AB = AC$，$AD = AD$，所以两个直角三角形全等，", 0.0),
        ("line", "故 $\\angle BAD = \\angle CAD$。", 0.0),
    ])),
    ("sequence", ("数列与不等式", [
        ("line", "已知数列 $\\{a_{n}\\}$ 满足 $a_{1} = 1$，$a_{n+1} = 2a_{n} + 1$，", 0.0),
        ("line", "则 $a_{n} + 1 = 2(a_{n-1} + 1)$，所以 $a_{n} = 2^{n} - 1$，", 0.0),
        ("line", "前 $n$ 项和 $S_{n} = 2^{n+1} - n - 2$，", 0.0),
        ("line", "当 $n \\geq 1$ 时，$S_{n} \\geq a_{n} \\geq 1$。", 0.0),
    ])),
    ("notes", ("课堂笔记：泰勒展开", [
        ("line", "笔记：泰勒展开 Taylor", 0.0),
        ("line", "$e^{x} = \\sum_{n=0}^{\\infty} \\frac{x^{n}}{n!} = 1 + x + \\frac{x^{2}}{2} + \\cdots$", 1.0),
        ("line", "$\\ln(1+x) = x - \\frac{x^{2}}{2} + \\frac{x^{3}}{3} - \\cdots$，$|x| < 1$", 1.0),
        ("line", "注意收敛半径。", 0.0),
    ])),
    ("answers", ("答题卡：选择与填空", [
        ("line", "一、选择题", 0.0),
        ("table", [["题号", "1", "2", "3", "4", "5"], ["答案", "B", "D", "A", "C", "B"]], [2.4] + [2.2] * 5, 0.5),
        ("line", "二、填空题", 0.0),
        ("line", "6. $\\frac{\\sqrt{3}}{2}$    7. $x > 2$ 或 $x < -1$    8. $-\\frac{1}{3}$", 0.0),
        ("line", "9. $(1, +\\infty)$    10. $\\frac{\\pi}{6}$", 0.0),
    ])),
    ("regression", ("双语作业：最小二乘", [
        ("line", "Homework 3. Least squares", 0.0),
        ("line", "$\\hat{\\beta} = (X^{T}X)^{-1}X^{T}y$，残差 $e = y - X\\hat{\\beta}$，", 0.0),
        ("line", "且 $X^{T}e = 0$，即残差与每个自变量正交。", 0.0),
    ])),
])
SHOW_USERS = ["C001", "C010", "C031", "C052"]
FORMULAS = [   # part 3 of the blind test: short display formulas from the scenes
    "f'(x) = 3x^{2} - 6x", "\\int_{0}^{1} e^{x} dx = e - 1", "E(X) = \\sum_{k=1}^{4} \\frac{k}{4} = \\frac{5}{2}",
    "T = 2\\pi\\sqrt{\\frac{l}{g}}", "a_{n} = 2^{n} - 1", "S_{n} = 2^{n+1} - n - 2", "\\frac{\\sqrt{3}}{2} + \\frac{1}{3}",
    "x^{2} - 5x + 6 = 0", "\\lim_{x \\to 0} \\frac{\\sin x}{x} = 1", "2H_{2}O_{2} \\rightarrow 2H_{2}O + O_{2}",
    "\\det A = 1 \\times 4 - 2 \\times 3 = -2", "\\omega = \\sqrt{\\frac{g}{l}}", "y = 3x + 2", "(a+b)^{2} = a^{2} + 2ab + b^{2}",
    "P(A) = \\frac{3}{8}", "\\angle ADB = 90^{\\circ}",
]


def scene_chars():
    s = set()
    for _, blocks in SCENES.values():
        for b in blocks:
            texts = [b[1]] if b[0] == "line" else [c for row in b[1] for c in row] if b[0] == "table" else []
            for t in texts:
                s |= set("".join(t.split("$")[0::2]))
    return s


def merged(w, *gens):
    """Union of glyph sources for one user; earlier sources win."""
    g = {"cjk": {}, "en": {}, "own_warp": {}}
    for src in gens:
        if src and w in src:
            for part in ("cjk", "en"):
                for c, vs in src[w].get(part, {}).items():
                    if vs and not g[part].get(c):
                        g[part][c] = vs
            if not g["own_warp"] and src[w].get("own_warp"):
                g["own_warp"] = src[w]["own_warp"]
    return g


class Ctx:
    def __init__(self):
        from p1.formula import hand_layout
        from p2.demo import load_mw
        hand_layout(0.7, 1.0, 1.0)
        self.users = pickle.load(open("data/p2/users.pkl", "rb"))
        ld = lambda p: pickle.load(open(p, "rb")) if os.path.exists(p) else {}
        self.gens = [ld("data/p2/gen.pkl"), ld("data/p2/scenes_gen.pkl"), ld("data/p2/demo_gen.pkl"),
                     ld("data/p2/blind_gen.pkl"), ld("data/p2/formula_gen.pkl")]
        self.mw = load_mw()
        self.default = pickle.load(open("data/p1/mw_symbols_all.pkl", "rb"))

    def page(self, w, mode, seed, glyph_user=None):
        """A page for user w; glyph_user (default w) supplies the formula glyphs and style."""
        from p1.formula import Writer
        from p2.demo import new_page
        from p2.pools import user_pool
        gu = glyph_user or w
        g = merged(gu, *self.gens)
        page = new_page(self.users[gu], g, self.mw, mode, seed)
        if mode == "p1v3":
            page.math = Writer(self.default, seed=seed, slant=page.slant, synth_root=True)
        else:
            page.math = Writer(user_pool(self.default, g["own_warp"], self.users[gu]["kit_digits"], g["en"]),
                               seed=seed, slant=0.0, synth_root=True)
        return page


def build(page, blocks):
    for b in blocks:
        if b[0] == "line":
            page.line(b[1], b[2])
        elif b[0] == "table":
            page.table(b[1], b[2], b[3])
        else:
            page.y += 62 * b[1]


def check(args):
    ctx = Ctx()
    w = args.user
    bad = []
    for name, (title, blocks) in SCENES.items():
        for mode in ("p1v3", "p2"):
            try:
                build(ctx.page(w, mode, 1), blocks)
            except (KeyError, ValueError) as e:
                bad.append((name, mode, str(e)))
    for f in FORMULAS:
        for mode in ("p1v3", "p2"):
            try:
                ctx.page(w, mode, 1).write(f"${f}$", 300, 600, 62)
            except (KeyError, ValueError) as e:
                bad.append(("formula", mode, str(e)))
    print("problems:", bad if bad else "none")


def gen(args):
    import torch
    from p2.demo import is_cjk
    from p2.generate import SDT, USERS, ZH_CONTENT, filter_variants, load_sdt, run
    users = pickle.load(open(USERS, "rb"))
    zh_content = pickle.load(open(ZH_CONTENT, "rb"))
    have = [pickle.load(open(p, "rb")) for p in ("data/p2/gen.pkl", "data/p2/demo_gen.pkl") if os.path.exists(p)]
    want = sorted(c for c in scene_chars() if is_cjk(c))
    print("not in SDT content:", "".join(c for c in want if c not in zh_content))
    zh = load_sdt("configs/CHINESE_CASIA.yml", os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"))
    out = {}
    for w in SHOW_USERS:
        need = [c for c in want if c in zh_content and not any(h.get(w, {}).get("cjk", {}).get(c) for h in have)]
        out[w] = {"cjk": {c: [] for c in need}, "en": {}}
        for v in range(args.variants):
            for a in range(0, len(need), 64):
                for c, s in run(zh, users[w]["zh_style"], zh_content, need[a:a + 64], 0.45, 120, seed=v).items():
                    out[w]["cjk"][c].append(s)
        print(w, len(need), "characters", flush=True)
    filter_variants(out, args.recog)
    pickle.dump(out, open("data/p2/scenes_gen.pkl", "wb"))
    print("wrote data/p2/scenes_gen.pkl")


def render(args):
    from p2.demo import OUT_DIR, crop_ink
    ctx = Ctx()
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = os.path.join(OUT_DIR, "_tmp_s.png")
    mp = os.path.join(OUT_DIR, "scenes.json")
    meta = OrderedDict(json.load(open(mp), object_pairs_hook=OrderedDict)) if args.only and os.path.exists(mp) else OrderedDict()
    for name, (title, blocks) in SCENES.items():
        if args.only and name not in args.only:
            continue
        e = {"title": title, "pages": {}}
        for w in SHOW_USERS:
            for mode in (("p1v3", "p2") if w == "C010" else ("p2",)):
                page = ctx.page(w, mode, seed=int(w[1:]) * 31 + len(name))
                build(page, blocks)
                page.render(tmp, int(w[1:]))
                f = f"scene_{name}_{w}_{mode}.jpg"
                e["pages"].setdefault(w, {})[mode] = {"file": f, "size": crop_ink(tmp, os.path.join(OUT_DIR, f), scale=0.46)}
        meta[name] = e
        print("scene", name, flush=True)
    for x in (tmp, tmp + ".boxes.json"):
        if os.path.exists(x):
            os.remove(x)
    meta = OrderedDict((n, meta[n]) for n in SCENES if n in meta)
    json.dump(meta, open(mp, "w"), indent=1, ensure_ascii=False)
    print("wrote", os.path.join(OUT_DIR, "scenes.json"))


def blind(args):
    from p1.page import EM, Page, Pen
    from p2.blind import OUT
    from p2.demo import crop_ink
    from p2.page import CJK_BOTTOM, HC
    ctx = Ctx()
    meta = json.load(open(os.path.join(OUT, "blind.json")))
    spans = pickle.load(open("data/p2/blind_spans.pkl", "rb"))
    pages = {(p["writer"], p["page"]): p for p in pickle.load(open("data/casia_comp/pages.pkl", "rb"))}
    rnd = random.Random(7)
    keys = sorted(meta)
    rnd.shuffle(keys)
    ws = sorted(ctx.users)
    conds = ["own", "other", "p1v3"]
    trials = []
    tmp = os.path.join(OUT, "_tmp_f.png")
    for t, key in enumerate(keys[:args.n]):
        w, i = key.rsplit("_", 1)
        sp = spans[w][int(i)]
        cond = conds[t % 3]
        latex = FORMULAS[t % len(FORMULAS)]
        other = rnd.choice([v for v in ws if v != w])
        pg = Page(None, Pen(4.0, 1), 1, slant=0.0)
        p = pages[(w, sp["page"])]
        idx = p["lines"][sp["line"]]["strokes"][sp["a"]:sp["b"]]
        st = [np.asarray(p["strokes"][k], np.float64)[:, :2] for k in idx]
        s = HC * EM / sp["Hc"]
        x_min = min(q[:, 0].min() for q in st)
        r = np.random.default_rng(t)
        for q in st:
            pg.pen.stroke((q - [x_min, sp["base"]]) * s + [300, 600 + CJK_BOTTOM * EM], dark=r.uniform(0.88, 1.0))
        page = ctx.page(w, "p1v3" if cond == "p1v3" else "p2", seed=1000 + t, glyph_user=other if cond == "other" else None)
        page.pen = pg.pen
        page.write(f"${latex}$", 300 + EM * 1.2, 600 + EM * 2.0, EM)
        pg.render(tmp, 1)
        f = f"f_{t:03d}_{cond}.png"
        trials.append({"id": key, "user": w, "cond": cond, "latex": latex, "other": other if cond == "other" else None,
                       "file": f, "size": crop_ink(tmp, os.path.join(OUT, f), scale=0.5)})
    for x in (tmp, tmp + ".boxes.json"):
        if os.path.exists(x):
            os.remove(x)
    json.dump(trials, open(os.path.join(OUT, "formula.json"), "w"), indent=1, ensure_ascii=False)
    print("wrote", len(trials), "formula trials")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "gen", "render", "blind"])
    ap.add_argument("--user", default="C010")
    ap.add_argument("--variants", type=int, default=6)
    ap.add_argument("--recog", default="runs/b2/recog.pt")
    ap.add_argument("--n", type=int, default=36)
    ap.add_argument("--only", nargs="*", help="render: only these scenes (others kept from scenes.json)")
    args = ap.parse_args()
    {"check": check, "gen": gen, "render": render, "blind": blind}[args.cmd](args)


if __name__ == "__main__":
    main()
