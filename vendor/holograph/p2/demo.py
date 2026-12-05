"""P2 showcase material: varied documents, real-vs-generated line pairs, glyph sheets.

  gen     (GPU) SDT glyphs for every character the showcase needs, for the demo users, filtered
          by the recogniser as in p2.generate          -> data/p2/demo_gen.pkl, demo_spans.pkl
  render  (CPU) every image of the showcase              -> runs/p2/demo/*.png|jpg, demo.json
  style   (CPU) page-style vector of the A32 page for all 60 users and each mode, against the
          user's real held-out pages                     -> runs/p2/demo/style.json

The real-vs-generated pairs: for each demo user, a span of 9-14 characters from one of their
held-out text lines (never used to build their kit), chosen to contain digits; the same text is
then generated from the user's kit. Both are drawn with the same pen at the same scale, so only
the glyph shapes and the layout differ.

  python -m p2.demo gen && python -m p2.demo render && python -m p2.demo style
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import pickle
import random
from collections import defaultdict

import numpy as np

DEMO_USERS = ["C001", "C006", "C010", "C011", "C015", "C019", "C031", "C037", "C044", "C052"]
DOC_USERS = ["C001", "C010", "C031", "C052"]
OUT_DIR = "runs/p2/demo"

DOCS = {
    "physics": [
        ("line", "例3 一辆汽车由静止开始做匀加速直线运动，", 0.0),
        ("line", "已知第 2 s 末的速度 v=6 m/s，求：", 0.0),
        ("line", "(1) 汽车的加速度 a，(2) 前 4 s 内的位移 x。", 0.0),
        ("line", "解：(1) 由 v=at 得 a=v/t=6/2=3", 0.0),
        ("line", "(2) x=at×t/2=3×4×4/2=24", 1.55),
        ("line", "答：加速度为 3，位移为 24 m。", 0.0),
    ],
    "bill": [
        ("line", "11月23日 周一 晴", 0.0),
        ("table", [["项目", "金额"], ["早饭", "3.5"], ["午饭", "18"], ["地铁", "8"], ["水果", "12.6"],
                   ["合计", "42.1"]], [3.2, 3.6], 0.6),
        ("line", "本周预算 300 元，还剩 257.9 元。", 0.0),
    ],
    "proof": [
        ("line", "Lemma 2. Let a+b=7 and ab=12.", 0.0),
        ("line", "Then (a-b)(a-b)=49-48=1,", 1.2),
        ("line", "so a-b=1 or a-b=-1.", 1.2),
        ("line", "Hence a=4, b=3 or a=3, b=4.", 1.2),
        ("line", "证毕。", 0.0),
    ],
    "diary": [
        ("line", "11月23日 星期一 晴 3 到 12 度", 0.0),
        ("line", "上午九点开组会，讨论了第 5 版实验结果，", 0.0),
        ("line", "下午把 60 位书写者的数据重新跑了一遍，", 0.0),
        ("line", "判别器的分数从 0.95 降到了 0.57。", 0.0),
    ],
}
VAR_CHARS = ["数", "的", "2", "5", "a", "x"]


def is_cjk(c):
    return "一" <= c <= "鿿"


def doc_chars():
    s = set()
    for blocks in DOCS.values():
        for b in blocks:
            if b[0] == "line":
                s |= set(b[1])
            elif b[0] == "table":
                for row in b[1]:
                    for cell in row:
                        s |= set(cell)
    return s


# ---------------------------------------------------------------- real spans

def find_span(rows_w, kit_pages, zh_content, skip_lines=()):
    from bench.b2_consistency import reliable
    by_line = defaultdict(list)
    for r in rows_w:
        if r["page"] not in kit_pages and (r["page"], r["line"]) not in skip_lines:
            by_line[(r["page"], r["line"])].append(r)

    def ok(c):
        return (is_cjk(c) and c in zh_content) or (c.isascii() and c.isdigit()) or c in ",，。."
    best, best_s = None, -1
    for key, rs in sorted(by_line.items()):
        rs.sort(key=lambda r: r["pos"])
        if [r["pos"] for r in rs] != list(range(len(rs))):
            continue
        for L in range(9, 15):
            for a in range(0, len(rs) - L + 1):
                seg = rs[a:a + L]
                txt = "".join(r["ch"] for r in seg)
                if not all(ok(c) for c in txt) or txt[0] in ",，。." or not is_cjk(txt[-1]) and not txt[-1].isdigit():
                    continue
                nd = sum(c.isdigit() for c in txt)
                if nd == 0:
                    continue
                s = 3 * min(nd, 4) + sum(reliable(r) for r in seg) / L + 0.05 * L
                if s > best_s:
                    best, best_s = (key, a, L), s
    if best is None:
        return None
    (page, line), a, L = best
    rs = sorted(by_line[(page, line)], key=lambda r: r["pos"])
    seg = rs[a:a + L]
    text = "".join(r["ch"] for r in seg).replace(",", "，")
    zh_h = [r["h"] for r in rs if r["kind"] == "cjk" and reliable(r)] or [r["h"] for r in rs if r["kind"] == "cjk"]
    base = float(np.median([r["y1"] for r in seg if r["kind"] == "cjk"]))
    return {"page": page, "line": line, "rows": seg, "a": seg[0]["strokes"][0], "b": seg[-1]["strokes"][1], "text": text,
            "raw_text": "".join(r["ch"] for r in seg), "Hc": float(np.median(zh_h)), "base": base}


# ---------------------------------------------------------------- gen (GPU)

def gen(args):
    import torch
    from p2.generate import EN, SDT, USERS, ZH_CONTENT, filter_variants, load_sdt, run
    from bench.b1_cross import render
    users = pickle.load(open(USERS, "rb"))
    zh_content = pickle.load(open(ZH_CONTENT, "rb"))
    en_content = pickle.load(open(f"{EN}/English_content.pkl", "rb"))
    rows = pickle.load(open("data/casia_comp/chars_aligned.pkl", "rb"))
    by_w = defaultdict(list)
    for r in rows:
        by_w[r["writer"]].append(r)
    spans = {}
    for w in DEMO_USERS:
        sp = find_span(by_w[w], set(users[w]["kit_pages"]), zh_content)
        spans[w] = sp
        print(w, sp and sp["raw_text"], flush=True)
    pickle.dump(spans, open("data/p2/demo_spans.pkl", "wb"))
    base = doc_chars() | set(VAR_CHARS)
    missing = [c for c in base if is_cjk(c) and c not in zh_content]
    if missing:
        print("not in SDT content, skipped:", "".join(missing))
    out = {}
    zh = load_sdt("configs/CHINESE_CASIA.yml", os.path.join(SDT, "model_zoo/Chinese/checkpoint-iter199999.pth"))
    for w in DEMO_USERS:
        need = base | (set(spans[w]["text"]) if spans[w] else set())
        zc = sorted(c for c in need if is_cjk(c) and c in zh_content)
        out[w] = {"cjk": {c: [] for c in zc}, "en": {}}
        for v in range(args.variants):
            for a in range(0, len(zc), 64):
                for c, s in run(zh, users[w]["zh_style"], zh_content, zc[a:a + 64], 0.45, 120, seed=v).items():
                    out[w]["cjk"][c].append(s)
        print(w, len(zc), "Chinese done", flush=True)
    del zh
    torch.cuda.empty_cache()
    en = load_sdt("configs/English_CASIA.yml", "data/sdt_en/checkpoint-iter91999.pth")
    ec = sorted(c for c in base | set("0123456789") if c.isascii() and c.isalnum() and c in en_content)
    for w in DEMO_USERS:
        u = users[w]
        dg = [render(s, width=1) for _, s in u["kit_digits"]] or [render(s, width=1) for s in u["held_zh"][:15]]
        style = np.stack([dg[i % len(dg)] for i in range(15)]).astype(np.uint8)
        out[w]["en"] = {c: [] for c in ec}
        for v in range(args.variants):
            for c, s in run(en, style, en_content, ec, 0.45, 120, seed=v).items():
                out[w]["en"][c].append(s)
    filter_variants(out, args.recog)
    pickle.dump(out, open("data/p2/demo_gen.pkl", "wb"))
    print("wrote data/p2/demo_gen.pkl")


# ---------------------------------------------------------------- render (CPU)

def load_mw():
    from p1.page import Library
    full = Library("data/p1/cjk_307_t045.pkl", "data/p1/mw_symbols.pkl", np.random.default_rng(0))
    sel = pickle.load(open("data/p1/mw_symbols_sel.pkl", "rb"))
    return {**full.mw, **sel}


def merged_gen(w, gen_all, gen_demo):
    g = {"cjk": dict(gen_all[w]["cjk"]), "en": dict(gen_all[w]["en"]), "own_warp": gen_all[w].get("own_warp", {})}
    if w in gen_demo:
        for part in ("cjk", "en"):
            for c, vs in gen_demo[w][part].items():
                if vs and not g[part].get(c):
                    g[part][c] = vs
    return g


def crop_ink(src, dst, pad=40, scale=0.5, full_width=False):
    from PIL import Image
    im = Image.open(src).convert("L")
    a = np.asarray(im)
    ys, xs = np.nonzero(a < 150)
    x0, x1 = (0, a.shape[1]) if full_width else (max(xs.min() - pad, 0), min(xs.max() + pad, a.shape[1]))
    box = (x0, max(ys.min() - pad, 0), x1, min(ys.max() + pad, a.shape[0]))
    out = Image.open(src).convert("RGB").crop(box)
    out = out.resize((int(out.width * scale), int(out.height * scale)), Image.LANCZOS)
    if dst.endswith(".jpg"):
        out.save(dst, quality=86)
    else:
        out.save(dst, optimize=True)
    return out.size


def new_page(user, gen, mw, mode, seed):
    from p1.page import Pen
    from p2.page import Source, StylePage
    rng = np.random.default_rng(seed)
    src = Source(user, gen, mw, mode, rng)
    page = StylePage(src, Pen(4.0, seed), seed, style=user["style"] if mode == "p2" else None)
    page.rng = random.Random(seed)
    return page


def build_blocks(page, blocks):
    for b in blocks:
        if b[0] == "line":
            page.line(b[1], b[2])
        elif b[0] == "table":
            page.table(b[1], b[2], b[3])
        else:
            page.y += 62 * b[1]


def render(args):
    from bench.b1_cross import render as rast
    from p1.page import EM, Page, Pen
    from p2.page import CJK_BOTTOM, HC, compose
    from PIL import Image
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = os.path.join(OUT_DIR, "_tmp.png")
    users = pickle.load(open("data/p2/users.pkl", "rb"))
    gen_all = pickle.load(open("data/p2/gen.pkl", "rb"))
    gen_demo = pickle.load(open("data/p2/demo_gen.pkl", "rb"))
    spans = pickle.load(open("data/p2/demo_spans.pkl", "rb"))
    pages = {(p["writer"], p["page"]): p for p in pickle.load(open("data/casia_comp/pages.pkl", "rb"))}
    mw = load_mw()
    meta = {"a32": {}, "docs": {}, "quiz": {}, "real_page": {}, "sheets": {}}

    # 1. the A32 answer sheet, every demo user, and the three modes for one user
    for w in DEMO_USERS:
        modes = ("p1v3", "p2_nostyle", "p2") if w in ("C010", "C031") else ("p2",)
        for m in modes:
            compose(users[w], merged_gen(w, gen_all, gen_demo), mw, m, seed=int(w[1:]), out_png=tmp)
            f = f"a32_{w}_{m}.jpg"
            meta["a32"].setdefault(w, {})[m] = {"file": f, "size": crop_ink(tmp, os.path.join(OUT_DIR, f), scale=0.46,
                                                                              full_width=True)}
        print("a32", w, flush=True)

    # 2. other documents
    for name, blocks in DOCS.items():
        for w in DOC_USERS:
            for m in (("p1v3", "p2") if w == "C010" else ("p2",)):
                page = new_page(users[w], merged_gen(w, gen_all, gen_demo), mw, m, seed=int(w[1:]) * 7 + len(name))
                build_blocks(page, blocks)
                page.render(tmp, int(w[1:]))
                f = f"doc_{name}_{w}_{m}.jpg"
                meta["docs"].setdefault(name, {}).setdefault(w, {})[m] = {
                    "file": f, "size": crop_ink(tmp, os.path.join(OUT_DIR, f), scale=0.46)}
        print("doc", name, flush=True)

    # 3. real vs generated line
    def draw_real(strokes_list, sp, pen):
        s = HC * EM / sp["Hc"]
        P = np.concatenate([np.asarray(t, np.float64)[:, :2] for t in strokes_list])
        x_min = P[:, 0].min()
        rng = np.random.default_rng(1)
        for t in strokes_list:
            q = (np.asarray(t, np.float64)[:, :2] - [x_min, sp["base"]]) * s + [300, 600 + CJK_BOTTOM * EM]
            pen.stroke(q, dark=rng.uniform(0.88, 1.0))
    for w in DEMO_USERS:
        sp = spans.get(w)
        if not sp:
            continue
        p = pages[(w, sp["page"])]
        idx = p["lines"][sp["line"]]["strokes"][sp["a"]:sp["b"]]
        rp = Page(None, Pen(4.0, 1), 1, slant=0.0)
        draw_real([p["strokes"][t] for t in idx], sp, rp.pen)
        rp.render(tmp, 1)
        e = {"text": sp["text"], "real": {"file": f"quiz_{w}_real.png"}}
        e["real"]["size"] = crop_ink(tmp, os.path.join(OUT_DIR, e["real"]["file"]), scale=0.5)
        for m in ("p2", "p1v3"):
            page = new_page(users[w], merged_gen(w, gen_all, gen_demo), mw, m, seed=int(w[1:]) + 100)
            page.write(sp["text"], 300, 600, EM)
            page.render(tmp, 1)
            e[m] = {"file": f"quiz_{w}_{m}.png"}
            e[m]["size"] = crop_ink(tmp, os.path.join(OUT_DIR, e[m]["file"]), scale=0.5)
        meta["quiz"][w] = e
        print("quiz", w, sp["text"], flush=True)

    # 4. one real held-out page per document user (different text: what their handwriting looks like)
    all_rows = pickle.load(open("data/casia_comp/chars_aligned.pkl", "rb"))
    for w in DOC_USERS:
        held = sorted({k[1] for k in pages if k[0] == w} - set(users[w]["kit_pages"]))
        p = pages[(w, held[0])]
        rows = [r for r in all_rows if r["writer"] == w and r["page"] == held[0] and r["kind"] == "cjk"]
        Hc = float(np.median([r["h"] for r in rows]))
        P = np.concatenate([np.asarray(t, np.float64)[:, :2] for t in p["strokes"]])
        s = min(HC * EM / Hc, 0.86 * 2444 / np.ptp(P[:, 0]))
        rp = Page(None, Pen(4.0, 2), 2, slant=0.0)
        rng = np.random.default_rng(2)
        for t in p["strokes"]:
            q = (np.asarray(t, np.float64)[:, :2] - P.min(0)) * s + [200, 200]
            rp.pen.stroke(q, dark=rng.uniform(0.88, 1.0))
        rp.render(tmp, 2)
        f = f"real_page_{w}.jpg"
        meta["real_page"][w] = {"file": f, "size": crop_ink(tmp, os.path.join(OUT_DIR, f), scale=0.46)}
        print("real page", w, flush=True)

    # 5. glyph sheets: what the user gives, what is generated, variation within a character
    def tile(imgs, cols, cell):
        rows_ = math.ceil(len(imgs) / cols)
        sheet = Image.new("L", (cols * cell, rows_ * cell), 255)
        for i, im in enumerate(imgs):
            sheet.paste(Image.fromarray(im).resize((cell, cell), Image.LANCZOS), ((i % cols) * cell, (i // cols) * cell))
        return sheet
    for w in DEMO_USERS:
        u = users[w]
        g = merged_gen(w, gen_all, gen_demo)
        sh = {}
        tile(list(u["zh_style"]), 15, 72).save(os.path.join(OUT_DIR, f"kit_zh_{w}.png"))
        sh["kit_zh"] = f"kit_zh_{w}.png"
        kd = [rast(s, size=96, width=2) for _, s in u["kit_digits"]][:30]
        if kd:
            tile(kd, min(len(kd), 15), 72).save(os.path.join(OUT_DIR, f"kit_dg_{w}.png"))
            sh["kit_dg"] = f"kit_dg_{w}.png"
        sh["n_kit_digits"] = len(u["kit_digits"])
        var = []
        for c in VAR_CHARS:
            pool = g["cjk"].get(c) or g["en"].get(c) or []
            vs = [rast(s, size=96, width=2) for s in pool[:5]]
            vs += [np.full((96, 96), 255, np.uint8)] * (5 - len(vs))
            var += vs
        tile(var, 5, 72).save(os.path.join(OUT_DIR, f"var_{w}.png"))
        sh["var"] = f"var_{w}.png"
        gl = [rast(g["en"][c][0], size=96, width=2) for c in "abcdefghijklmnopqrstuvwxyz0123456789" if g["en"].get(c)]
        tile(gl, 18, 60).save(os.path.join(OUT_DIR, f"gen_en_{w}.png"))
        sh["gen_en"] = f"gen_en_{w}.png"
        meta["sheets"][w] = sh
    os.remove(tmp)
    if os.path.exists(tmp + ".boxes.json"):
        os.remove(tmp + ".boxes.json")
    meta["users"] = {w: {k: users[w]["style"][k] for k in ("slant_cjk", "rel_h_digit", "gap_cjk")} for w in DEMO_USERS}
    json.dump(meta, open(os.path.join(OUT_DIR, "demo.json"), "w"), indent=1, ensure_ascii=False, default=float)
    print("wrote", OUT_DIR)


# ---------------------------------------------------------------- style (CPU)

def _style_one(job):
    w, m = job
    from bench.b2_text import char_features
    from p2.page import compose
    from p2.user import page_style
    users = pickle.load(open("data/p2/users.pkl", "rb"))
    gen_all = pickle.load(open("data/p2/gen.pkl", "rb"))
    mw = pickle.load(open("data/p1/mw_symbols_sel.pkl", "rb"))
    gl = compose(users[w], gen_all[w], mw, m, seed=int(w[1:]))
    rows = []
    for i, g in enumerate(gl):
        c = char_features(g["strokes"])
        rows.append({**c, "kind": g["kind"] if g["kind"] in ("cjk", "digit") else "other", "top1": True, "logp": 0.0,
                     "page": 0, "line": g["line"], "pos": i})
    ps = page_style(rows, shrink=False)
    return w, m, {k: ps[f"raw_{k}"] for k in ("rel_h_digit", "base_off_digit", "gap_cjk", "gap_digit", "slant_cjk",
                                               "slant_digit")}


def style(args):
    users = pickle.load(open("data/p2/users.pkl", "rb"))
    jobs = [(w, m) for w in sorted(users) for m in ("p1v3", "p2_nostyle", "p2")]
    with mp.get_context("spawn").Pool(args.procs) as pool:
        res = pool.map(_style_one, jobs)
    out = {}
    for w, m, v in res:
        hs = users[w]["held_style"]
        out.setdefault(w, {"real": {k: hs[f"raw_{k}"] for k in v}, "n_real": {k: hs[f"n_{k}"] for k in v}})[m] = v
    os.makedirs(OUT_DIR, exist_ok=True)
    json.dump(out, open(os.path.join(OUT_DIR, "style.json"), "w"), indent=1, default=float)
    print("wrote", os.path.join(OUT_DIR, "style.json"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["gen", "render", "style"])
    ap.add_argument("--variants", type=int, default=6)
    ap.add_argument("--recog", default="runs/b2/recog.pt")
    ap.add_argument("--procs", type=int, default=10)
    args = ap.parse_args()
    {"gen": gen, "render": render, "style": style}[args.cmd](args)


if __name__ == "__main__":
    main()
