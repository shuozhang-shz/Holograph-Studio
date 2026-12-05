"""P10: the neatest hands from open-source Chinese glyphs, made to look written (2026-11-27, the
user's suggestion: SDT's Chinese never gets as upright and clean as careful homework).

Sources (data/fonts/, downloaded with the user's approval; licences kept next to them):
  mmah    Make Me a Hanzi (Arphic AR PL KaitiM GB / UKai): 9574 characters with stroke order and
          stroke centre lines (medians). Arphic Public License.
  lxgw    LXGW WenKai (霞鹜文楷), SIL OFL 1.1: outlines only; each glyph is rendered, thinned and
          traced (p3.paper), so strokes are in reading order, not true stroke order.
  yozai   Yozai (悠哉字体, from YozFont), SIL OFL 1.1: a thin hard-pen hand; outlines, as lxgw.
  xiaolai Xiaolai (小赖字体, from SetoFont), SIL OFL 1.1: a round, childlike hand; outlines, as lxgw.

Every occurrence of a character is one of `variants` drafts, each perturbed like a careful hand:
the whole character turned / sheared / scaled a little, every stroke shifted, turned and scaled on
its own, a smooth wobble along the stroke, corners rounded by the pen, stroke ends a little longer
or shorter. `amount` scales all of it (1 = a careful student).

The preset copies preset_neatest (its letters, digits, symbols, page style and tidy settings),
replacing only the Chinese.

  python3 -m p10.font_hand --source mmah --name kai --zh 楷书工整 --amount 1.0
  python3 -m p10.font_hand --source lxgw --name wenkai --zh 文楷工整 --amount 1.0
  python3 -m p10.font_hand --source yozai --name yozai --zh 悠哉硬笔 --amount 1.0
  python3 -m p10.font_hand --source xiaolai --name xiaolai --zh 小赖圆体 --amount 1.0
  -> data/p3/preset_<name>/ , runs/p10/font_<name>.png
"""
import argparse
import json
import os
import pickle
import shutil

import numpy as np

UNIT = 3.0            # character height in the units of the SDT glyph libraries
STEP = 0.05           # point spacing after resampling (units)


# ------------------------------------------------------------------ sources
def mmah(chars=None):
    out = {}
    for line in open("data/fonts/mmah/graphics.txt", encoding="utf-8"):
        d = json.loads(line)
        c = d["character"]
        if chars is not None and c not in chars:
            continue
        # graphics.txt coordinates: 1024 box, y up, baseline offset 900
        out[c] = [np.array([[x, 900 - y] for x, y in m], np.float64) * (UNIT / 1024.0) for m in d["medians"]]
    return out


FONTS = {"lxgw": "data/fonts/lxgw/LXGWWenKai-Regular.ttf",
         "yozai": "data/fonts/yozai/Yozai-Regular.ttf",
         "xiaolai": "data/fonts/xiaolai/Xiaolai-Regular.ttf"}
LICENCE = {"mmah": "Make Me a Hanzi (Arphic Public License)", "lxgw": "LXGW WenKai (SIL OFL 1.1)",
           "yozai": "Yozai, LXGW, from YozFont (SIL OFL 1.1)", "xiaolai": "Xiaolai, LXGW, from SetoFont (SIL OFL 1.1)"}


def outline(chars, path, px=160):
    """an outline font: render, thin, trace"""
    from PIL import Image, ImageDraw, ImageFont
    from p3.paper import merge_through_junctions, thin, trace
    font = ImageFont.truetype(path, int(px * 0.8))
    out = {}
    for c in chars:
        im = Image.new("L", (px, px), 0)
        d = ImageDraw.Draw(im)
        d.text((px * 0.1, px * 0.0), c, fill=255, font=font)
        m = np.asarray(im) > 110
        if m.sum() < 20:
            continue
        S = trace(thin(m), min_len=3)
        try:
            S = merge_through_junctions(S)
        except Exception:
            pass
        S = [np.asarray(s, np.float64) for s in S if len(s) >= 2]
        # thinning spurs: short pieces with an end touching a longer piece (a lone short piece is a dot)
        L = [float(np.hypot(*np.diff(s, axis=0).T).sum()) for s in S]
        keep = []
        for i, s in enumerate(S):
            if L[i] < 0.07 * px:
                ends = [s[0], s[-1]]
                touch = any(np.hypot(*(S[j] - e).T).min() < 0.03 * px for j in range(len(S)) if j != i and L[j] > L[i] for e in ends)
                if touch:
                    continue
            keep.append(s)
        S = keep
        # specks the thinning leaves outside the character's body
        if len(S) > 1:
            Lk = [float(np.hypot(*np.diff(s, axis=0).T).sum()) for s in S]
            body = np.concatenate([s for s, l in zip(S, Lk) if l >= 0.06 * px] or S)
            lo, hi = body.min(0) - 0.04 * px, body.max(0) + 0.04 * px
            S = [s for s, l in zip(S, Lk) if l >= 0.06 * px or ((s >= lo) & (s <= hi)).all()]
        if not S:
            continue
        S.sort(key=lambda s: (round(s[:, 1].min() / (px * 0.12)), s[:, 0].min()))     # rows, then left to right
        out[c] = [s * (UNIT / (px * 0.8)) for s in S]
    return out


# ------------------------------------------------------------------ stroke order and joins
def _arclen(s):
    return np.r_[0, np.cumsum(np.hypot(*np.diff(s, axis=0).T))]


def order_like(pieces, medians):
    """put traced outline pieces in the true stroke order of the same character (Make Me a Hanzi
    medians): each piece goes to the nearest median stroke, turned to run the same way, pieces of
    one stroke in order along it and joined when they touch"""
    def norm(P, ref):
        lo, hi = ref.min(0), ref.max(0)
        return (P - lo) / np.maximum(hi - lo, 1e-6)
    A = np.concatenate(pieces)
    B = np.concatenate(medians)
    M = [_resample(norm(m, B), 0.01) for m in medians]
    tagged = []
    for s in pieces:
        q = norm(s, A)
        d = [np.hypot(*(q[:, None] - m[None]).transpose(2, 0, 1)).min(1).mean() for m in M]
        k = int(np.argmin(d))
        m = M[k]
        pos = lambda v: int(np.hypot(*(m - v).T).argmin())
        a, b = pos(q[0]), pos(q[-1])
        if b < a:
            s, a, b = s[::-1], b, a
        tagged.append((k, (a + b) / 2, s))
    tagged.sort(key=lambda t: (t[0], t[1]))
    out, last = [], None
    for k, _, s in tagged:
        if last == k and np.hypot(*(out[-1][-1] - s[0])) < 0.15 * UNIT:
            out[-1] = np.vstack([out[-1], s])
        else:
            out.append(s)
        last = k
    return out


def _dir(s, end, n=4):
    v = (s[-1] - s[max(0, len(s) - 1 - n)]) if end else (s[min(len(s) - 1, n)] - s[0])
    return v / max(np.hypot(*v), 1e-9)


def _bezier(p0, p1, p2, p3):
    L = np.hypot(*(p3 - p0)) + 1e-9
    t = np.linspace(0, 1, max(3, int(1.3 * L / STEP)))[:, None]
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def cursive(strokes, rng, rate):
    """a writer in a little hurry: the pen does not always lift between strokes. Close stroke pairs
    (in writing order) are joined by the pen's path from one to the next, leaving along the end's
    direction and arriving along the next stroke's; when not joined, a stroke end sometimes trails
    a short tail toward where the pen goes next. rate 0: none."""
    if rate <= 0 or len(strokes) < 2:
        return strokes
    out = [strokes[0]]
    for s in strokes[1:]:
        e, b = out[-1][-1], s[0]
        d = np.hypot(*(b - e)) / UNIT
        p = rate * np.clip(1 - d / 0.3, 0, 1) ** 1.5
        if rng.random() < p:
            k = d * UNIT * rng.uniform(0.25, 0.45)
            c = _bezier(e, e + _dir(out[-1], True) * k, b - _dir(s, False) * k, b)
            out[-1] = np.vstack([out[-1], c[1:-1], s])
            continue
        if len(out[-1]) >= 3 and d < 0.6 and rng.random() < 0.4 * rate:
            to = (b - e) / max(np.hypot(*(b - e)), 1e-9)
            L = d * UNIT * rng.uniform(0.08, 0.2)
            o = _dir(out[-1], True)
            out[-1] = np.vstack([out[-1], _bezier(e, e + o * L * 0.5, e + to * L * 0.7, e + (0.4 * o + to) / 1.4 * L)[1:]])
        out.append(s)
    return out


# ------------------------------------------------------------------ a careful hand
def _resample(s, step=STEP):
    if len(s) < 2:
        return s
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(s, axis=0).T))]
    if d[-1] < step:
        return s[[0, -1]]
    t = np.linspace(0, d[-1], max(2, int(d[-1] / step) + 1))
    return np.stack([np.interp(t, d, s[:, 0]), np.interp(t, d, s[:, 1])], 1)


def _smooth_noise(n, rng, sigma):
    """smooth 1-d noise of n samples, unit sd"""
    k = max(3, int(sigma * 3))
    x = rng.normal(0, 1, n + 2 * k)
    w = np.exp(-0.5 * (np.arange(-k, k + 1) / sigma) ** 2)
    y = np.convolve(x, w / w.sum(), "valid")[:n]
    return y / max(y.std(), 1e-6)


def _rot(a):
    return np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])


def _field(rng, amp):
    """a smooth displacement field over the character (a few long waves): neighbouring points move
    together, so strokes that meet keep meeting"""
    waves = []
    for _ in range(3):
        k = rng.normal(0, 1, 2)
        k = k / max(np.hypot(*k), 1e-9) * rng.uniform(1.2, 2.4) * np.pi / UNIT
        waves.append((k, rng.uniform(0, 2 * np.pi), rng.normal(0, amp, 2) / np.sqrt(3)))
    return lambda P: P + sum(np.sin(P @ k + ph)[:, None] * a for k, ph, a in waves)


def perturb(strokes, rng, amount=1.0, stroke_amount=None):
    """the whole character turned / sheared / scaled a little and bent by a smooth field; each
    stroke shifted a little on its own (stroke_amount, default 0.4 * amount: more breaks the joins);
    a smooth wobble along the stroke and corners rounded by the pen"""
    a = amount
    b = 0.4 * a if stroke_amount is None else stroke_amount
    P = np.concatenate(strokes)
    c0 = (P.min(0) + P.max(0)) / 2
    G = _rot(np.radians(rng.normal(0, 1.2 * a))) @ np.array([[1 + rng.normal(0, 0.03 * a), rng.normal(0, 0.03 * a)],
                                                              [0, 1 + rng.normal(0, 0.03 * a)]])
    F = _field(rng, 0.035 * UNIT * a)
    out = []
    for s in strokes:
        s = _resample(np.asarray(s, np.float64))
        cs = s.mean(0)
        R = _rot(np.radians(rng.normal(0, 1.5 * b))) * (1 + rng.normal(0, 0.035 * b))
        s = (s - cs) @ R.T + cs + rng.normal(0, 0.016 * UNIT * b, 2)
        s = F(s)
        if len(s) >= 4:                         # a smooth wobble along the stroke
            amp = 0.006 * UNIT * a
            s = s + np.stack([_smooth_noise(len(s), rng, 5), _smooth_noise(len(s), rng, 5)], 1) * amp
            k = np.array([0.25, 0.5, 0.25])     # the pen rounds sharp corners a little
            s = np.vstack([s[:1], np.stack([np.convolve(s[:, 0], k, "valid"), np.convolve(s[:, 1], k, "valid")], 1), s[-1:]])
        out.append((s - c0) @ G.T + c0)
    return out


def _render(strokes, size=96, width=2):
    """plain PIL drawing for the look sheets (no torch needed)"""
    from PIL import Image, ImageDraw
    P = np.concatenate(strokes)
    lo, hi = P.min(0), P.max(0)
    k = 0.8 * size / max((hi - lo).max(), 1e-6)
    off = size / 2 - (lo + hi) / 2 * k
    im = Image.new("L", (size, size), 255)
    d = ImageDraw.Draw(im)
    for s in strokes:
        q = [tuple(v) for v in s * k + off]
        if len(q) >= 2:
            d.line(q, fill=0, width=width, joint="curve")
    return np.asarray(im)


def draft(strokes, rng, amount, sa=None, joins=0.0):
    return cursive(perturb(strokes, rng, amount, sa), rng, joins)


def sheet(lib, chars, path, rng, amount, n=4, sa=None, joins=0.0):
    """a look: each row one character, drafts side by side"""
    from PIL import Image
    render = _render
    rows = []
    for c in chars:
        if c in lib:
            rows.append(np.concatenate([render(draft(lib[c], rng, amount, sa, joins), size=96) for _ in range(n)], 1))
    Image.fromarray(np.concatenate(rows, 0)).save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["mmah"] + list(FONTS), required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--zh", required=True)
    ap.add_argument("--amount", type=float, default=1.0)
    ap.add_argument("--variants", type=int, default=8)
    ap.add_argument("--joins", type=float, default=0.4, help="how often the pen stays down between close strokes")
    ap.add_argument("--base", default="data/p3/preset_neatest")
    ap.add_argument("--look-only", action="store_true")
    a = ap.parse_args()
    rng = np.random.default_rng(sum(map(ord, a.name)))
    if a.source == "mmah":
        lib = mmah()
    else:
        # GB2312 level 1 (3755 common characters) and level 2, as far as the font goes
        want = []
        for hi in range(0xB0, 0xF8):
            for lo in range(0xA1, 0xFF):
                try:
                    want.append(bytes([hi, lo]).decode("gb2312"))
                except UnicodeDecodeError:
                    pass
        if a.look_only:
            want = list("概率论与数理统计设随机变量的密度求解令则")
        lib = outline(want, FONTS[a.source])
        med = mmah(set(lib))
        lib = {c: (order_like(v, med[c]) if c in med else v) for c, v in lib.items()}
    print(f"{a.source}: {len(lib)} characters", flush=True)
    os.makedirs("runs/p10", exist_ok=True)
    sa = None
    sheet(lib, "概率论与数理统计设随机变量的密度求解令则", f"runs/p10/font_{a.name}.png", rng, a.amount, sa=sa, joins=a.joins)
    if a.look_only:
        return
    from bench.b1_cross import render
    d = f"data/p3/preset_{a.name}"
    if os.path.exists(d):
        shutil.rmtree(d)
    os.makedirs(d)
    for f in ("kit.pkl", "gen.pkl", "targets.json", "calib.json"):
        if os.path.exists(os.path.join(a.base, f)):
            shutil.copy(os.path.join(a.base, f), d)
    kit = pickle.load(open(f"{d}/kit.pkl", "rb"))
    gen = pickle.load(open(f"{d}/gen.pkl", "rb"))
    gen["cjk"] = {c: [draft(s, rng, a.amount, sa, a.joins) for _ in range(a.variants)] for c, s in lib.items()}
    gen["own_cjk"] = {}
    refs = [c for c in "永我的是你们国说道题解得数想写" if c in lib]
    kit["zh_style"] = np.stack([render(lib[refs[i % len(refs)]], width=1) for i in range(15)]).astype(np.uint8)
    kit["kit_zh"] = [(c, lib[c]) for c in refs]
    pre = dict(kit.get("preset", {}))
    pre.update(name=a.name, zh=a.zh, chinese_from=LICENCE[a.source],
               font_amount=a.amount, font_joins=a.joins)
    pre.pop("zh_writers", None)
    kit["preset"] = pre
    pickle.dump(kit, open(f"{d}/kit.pkl", "wb"))
    pickle.dump(gen, open(f"{d}/gen.pkl", "wb"))
    print(f"{d}: {len(gen['cjk'])} Chinese characters x {a.variants} drafts", flush=True)


if __name__ == "__main__":
    main()
