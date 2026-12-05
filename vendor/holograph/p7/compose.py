"""P7: symbols with no handwritten sample of their own, built from samples the pool does have, so
they come from the same hand (mirror ⇒ into ⇐, ⊂ with a slash for ⊄, three ∫ for ∭, dots for
∴ and ⋱ ...), and as a last resort the font's own skeleton with a hand tremor.

compose(writer, glyph, em) -> (strokes, "compose:<recipe>" | "fallback:skeleton") or None

Strokes are in the glyph's box (px, y down), like every other glyph the writer places.
"""
import math

import numpy as np


# ------------------------------------------------------------------ helpers

def _sample(w, label):
    pool = w.pool.get(label)
    if not pool:
        return None
    return [np.asarray(s, np.float64) for s in pool[w.rng.randrange(len(pool))]]


def _bounds(strokes):
    P = np.concatenate(strokes)
    return P.min(0), P.max(0)


def fit(strokes, box, mode="aspect"):
    """place strokes in box: "aspect" (fit, centred), "stretch" (fill), "width" (fit the width)"""
    lo, hi = _bounds(strokes)
    w, h = max(hi[0] - lo[0], 1e-6), max(hi[1] - lo[1], 1e-6)
    x0, y0, x1, y1 = box
    bw, bh = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)
    if mode == "stretch":
        kx, ky = bw / w, bh / h
    elif mode == "width":
        kx = ky = bw / w
    else:
        kx = ky = min(bw / w, bh / h)
    c, cb = (lo + hi) / 2, np.array([(x0 + x1) / 2, (y0 + y1) / 2])
    return [(s - c) * (kx, ky) + cb for s in strokes]


def mirror_x(strokes):
    return [s * (-1, 1) for s in strokes]


def mirror_y(strokes):
    return [s * (1, -1) for s in strokes]


def rotate(strokes, deg):
    t = math.radians(deg)
    R = np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]])
    return [s @ R for s in strokes]


def line(w, a, b, n=8, em=62.0, wob=0.004):
    t = np.linspace(0, 1, n)[:, None]
    a, b = np.asarray(a, float), np.asarray(b, float)
    return a + (b - a) * t + w.nprng.normal(0, wob * em, (n, 2))


def split(box, frac, axis=1):
    """box -> (first part, second part) along y (axis 1) or x (axis 0)"""
    x0, y0, x1, y1 = box
    if axis == 1:
        m = y0 + (y1 - y0) * frac
        return [x0, y0, x1, m], [x0, m, x1, y1]
    m = x0 + (x1 - x0) * frac
    return [x0, y0, m, y1], [m, y0, x1, y1]


def shrink(box, k):
    x0, y0, x1, y1 = box
    cx, cy, hw, hh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 * k, (y1 - y0) / 2 * k
    return [cx - hw, cy - hh, cx + hw, cy + hh]


def dots(w, centres, size, em):
    out = []
    for c in centres:
        d = _sample(w, ".")
        if d is None:
            ang = np.linspace(0, 2 * math.pi, 7)[:, None]
            d = [np.hstack([np.cos(ang), np.sin(ang)])]
        out += fit(d, [c[0] - size / 2, c[1] - size / 2, c[0] + size / 2, c[1] + size / 2])
    return out


def slash_over(w, base, box, em):
    """a relation with a stroke through it (≢, ∉, ⊄, ∄, ∤): the base, then one slanted line"""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    hgt = (y1 - y0) * 1.15
    dx = 0.3 * hgt
    return base + [line(w, (cx + dx / 2, (y0 + y1) / 2 - hgt / 2), (cx - dx / 2, (y0 + y1) / 2 + hgt / 2), em=em)]


def brace(w, box, up, em):
    """⏞ / ⏟: a long horizontal curly brace drawn in one stroke"""
    x0, y0, x1, y1 = box
    t = np.linspace(0, 1, 40)
    L, H = x1 - x0, y1 - y0
    # two quarter-curls at the ends, a point in the middle
    y = np.where(t < 0.5, np.tanh(18 * t) - np.exp(-((t - 0.5) / 0.03) ** 2) * 0.9,
                 np.tanh(18 * (1 - t)) - np.exp(-((t - 0.5) / 0.03) ** 2) * 0.9)
    y = (y - y.min()) / max(np.ptp(y), 1e-6)
    ys = (y1 - y * H) if up else (y0 + y * H)
    path = np.stack([x0 + t * L, ys], 1) + w.nprng.normal(0, 0.003 * em, (40, 2))
    return [path]


def ring(w, box, em, n=24):
    x0, y0, x1, y1 = box
    a = np.linspace(0.3, 0.3 + 2 * math.pi * 1.05, n)
    return [np.stack([(x0 + x1) / 2 + (x1 - x0) / 2 * np.cos(a), (y0 + y1) / 2 + (y1 - y0) / 2 * np.sin(a)], 1)
            + w.nprng.normal(0, 0.003 * em, (n, 2))]


# ------------------------------------------------------------------ recipes: cp -> function(w, box, em) -> strokes

def alias(label, mode="aspect"):
    def f(w, box, em):
        s = _sample(w, label)
        return fit(s, box, mode) if s else None
    f.uses = (label,)
    return f


def transformed(label, fn, mode="aspect"):
    def f(w, box, em):
        s = _sample(w, label)
        return fit(fn(s), box, mode) if s else None
    f.uses = (label,)
    return f


def slashed(label):
    def f(w, box, em):
        s = _sample(w, label)
        return slash_over(w, fit(s, shrink(box, 0.9)), box, em) if s else None
    f.uses = (label,)
    return f


def stacked(top, bottom, frac=0.6):
    def f(w, box, em):
        a, b = _sample(w, top), _sample(w, bottom)
        if not (a and b):
            return None
        bt, bb = split(box, frac)
        return fit(a, bt) + fit(b, shrink(bb, 0.8))
    f.uses = (top, bottom)
    return f


def side(*labels):
    def f(w, box, em):
        ss = [_sample(w, l) for l in labels]
        if not all(ss):
            return None
        out, x0, x1 = [], box[0], box[2]
        k = (x1 - x0) / len(ss)
        for i, s in enumerate(ss):
            out += fit(s, [x0 + i * k, box[1], x0 + (i + 1) * k, box[3]])
        return out
    f.uses = labels
    return f


def dot_over(label):
    def f(w, box, em):
        s = _sample(w, label)
        if not s:
            return None
        top, bot = split(box, 0.3)
        return fit(s, bot) + dots(w, [((top[0] + top[2]) / 2, (top[1] + top[3]) / 2)], 0.08 * em, em)
    f.uses = (label,)
    return f


def three_dots(kind):
    def f(w, box, em):
        x0, y0, x1, y1 = box
        s = 0.14 * em
        if kind == "therefore":
            cs = [((x0 + x1) / 2, y0 + s), (x0 + s, y1 - s), (x1 - s, y1 - s)]
        elif kind == "because":
            cs = [(x0 + s, y0 + s), (x1 - s, y0 + s), ((x0 + x1) / 2, y1 - s)]
        else:                                                    # ⋱
            cs = [(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k) for k in (0.15, 0.5, 0.85)]
        return dots(w, cs, s, em)
    f.uses = (".",)
    return f


def blackboard(letter):
    """\\mathbb{X} the way people write it: the letter with its left stem doubled"""
    def f(w, box, em):
        s = _sample(w, letter)
        if not s:
            return None
        s = fit(s, box)
        lo, hi = _bounds(s)
        # the most vertical stroke on the left: doubled a little to the right
        best, bx = None, 1e9
        for st in s:
            d = st[-1] - st[0]
            if np.ptp(st[:, 1]) > 0.5 * (hi[1] - lo[1]) and abs(d[0]) < 0.4 * abs(d[1]) + 1e-6:
                if st[:, 0].mean() < bx:
                    best, bx = st, st[:, 0].mean()
        if best is None:
            return s
        return s + [best + (0.13 * (hi[0] - lo[0]), 0)]
    f.uses = (letter,)
    return f


def angstrom(w, box, em):
    a = _sample(w, "A")
    if not a:
        return None
    top, bot = split(box, 0.25)
    return fit(a, bot) + ring(w, shrink(top, 0.6), em)


angstrom.uses = ("A",)


def int_ring(label, n):
    def f(w, box, em):
        s = _sample(w, label)
        if not s:
            return None
        out = fit(s, box)
        x0, y0, x1, y1 = box
        return out + ring(w, [x0 + 0.15 * (x1 - x0), (y0 + y1) / 2 - 0.12 * (y1 - y0), x1 - 0.15 * (x1 - x0),
                              (y0 + y1) / 2 + 0.12 * (y1 - y0)], em)
    f.uses = (label,)
    return f


def underscore(w, box, em):
    x0, y0, x1, y1 = box
    return [line(w, (x0, y1), (x1, y1), em=em)]


def dollar(w, box, em):
    s = _sample(w, "S")
    if not s:
        return None
    x0, y0, x1, y1 = box
    return fit(s, shrink(box, 0.85)) + [line(w, ((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1), em=em)]


dollar.uses = ("S",)


def ddagger(w, box, em):
    s = _sample(w, "\\dagger")
    if not s:
        return None
    x0, y0, x1, y1 = box
    y = y0 + 0.72 * (y1 - y0)
    return fit(s, box) + [line(w, (x0 + 0.2 * (x1 - x0), y), (x1 - 0.2 * (x1 - x0), y), em=em)]


ddagger.uses = ("\\dagger",)


def diamond(w, box, em):
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    pts = [(cx, y0), (x1, cy), (cx, y1), (x0, cy), (cx, y0)]
    return [np.concatenate([line(w, pts[k], pts[k + 1], 6, em) for k in range(4)])]


def asymp(w, box, em):
    x0, y0, x1, y1 = box
    t = np.linspace(0, math.pi, 12)
    xs = x0 + (x1 - x0) * t / math.pi
    h = (y1 - y0) / 4                       # ⌣ over ⌢, the two arcs close in the middle without touching
    return [np.stack([xs, y0 + 0.5 * h + 0.6 * h * np.sin(t)], 1), np.stack([xs, y1 - 0.5 * h - 0.6 * h * np.sin(t)], 1)]


RECIPES = {
    0x22F1: three_dots("ddots"), 0x2234: three_dots("therefore"), 0x2235: three_dots("because"),
    0x131: alias("i"), 0x237: alias("j"), 0x22C6: alias("*"), 0x2217: alias("*"), 0x2022: alias("\\bullet"),
    0x2A7D: alias("\\le"), 0x2A7E: alias("\\ge"), 0x2AAF: alias("\\le"), 0x2AB0: alias("\\ge"),
    0x227A: alias("<"), 0x227B: alias(">"), 0x227C: alias("\\le"), 0x227D: alias("\\ge"),
    0x2250: dot_over("="), 0x2254: side(":", "="), 0x2255: side("=", ":"),
    0x2225: alias("\\|", "stretch"), 0x2016: alias("\\|", "stretch"), 0x2224: slashed("|"), 0x2226: slashed("\\|"),
    0x224D: asymp, 0x2272: stacked("<", "\\sim"), 0x2273: stacked(">", "\\sim"),
    0x2204: slashed("\\exists"), 0x2262: slashed("\\equiv"), 0x226E: slashed("<"), 0x226F: slashed(">"),
    0x2270: slashed("\\le"), 0x2271: slashed("\\ge"), 0x2284: slashed("\\subset"), 0x2285: slashed("\\supset"),
    0x2288: slashed("\\subseteq"), 0x2289: slashed("\\supseteq"), 0x220C: slashed("\\ni"), 0x2241: slashed("\\sim"),
    0x2247: slashed("\\cong"), 0x2249: slashed("\\approx"), 0x2209: slashed("\\in"),
    0x21D0: transformed("\\Rightarrow", mirror_x, "width"), 0x27F8: transformed("\\Rightarrow", mirror_x, "stretch"),
    0x27F9: alias("\\Rightarrow", "stretch"), 0x27FA: alias("\\Leftrightarrow", "stretch"),
    0x27F5: transformed("\\longrightarrow", mirror_x, "stretch"), 0x27F6: alias("\\longrightarrow", "stretch"),
    0x2190: transformed("\\rightarrow", mirror_x, "width"), 0x2192: alias("\\rightarrow", "width"),
    0x2197: transformed("\\rightarrow", lambda s: rotate(s, 45)), 0x2198: transformed("\\rightarrow", lambda s: rotate(s, -45)),
    0x2196: transformed("\\rightarrow", lambda s: rotate(s, 135)), 0x2199: transformed("\\rightarrow", lambda s: rotate(s, -135)),
    0x21D1: transformed("\\Rightarrow", lambda s: rotate(s, 90)), 0x21D3: transformed("\\Rightarrow", lambda s: rotate(s, -90)),
    0x2195: transformed("\\leftrightarrow", lambda s: rotate(s, 90)),
    0x22A5: alias("\\perp"), 0x27C2: alias("\\perp"), 0x22A4: alias("\\top"),
    0x228B: transformed("\\subsetneq", mirror_x), 0x2283: transformed("\\subset", mirror_x),
    0x2287: transformed("\\subseteq", mirror_x), 0x220B: transformed("\\in", mirror_x),
    0x2210: transformed("\\prod", mirror_y), 0x22C2: transformed("\\bigcup", mirror_y), 0x22C3: alias("\\bigcup"),
    0x222D: side("\\int", "\\int", "\\int"), 0x222C: side("\\int", "\\int"), 0x222F: int_ring("\\iint", 2),
    0x2230: int_ring("\\iint", 3),
    0x2C6: alias("\\hat", "stretch"), 0x302: alias("\\hat", "stretch"), 0x2DC: alias("\\tilde", "stretch"),
    0x303: alias("\\tilde", "stretch"), 0x30C: transformed("\\hat", mirror_y, "stretch"),
    0x2C7: transformed("\\hat", mirror_y, "stretch"), 0x20D7: alias("\\vec", "stretch"),
    0x23DE: lambda w, b, em: brace(w, b, True, em), 0x23DF: lambda w, b, em: brace(w, b, False, em),
    0xB5: alias("\\mu"), 0x3BC: alias("\\mu"), 0xB0: alias("\\circ"), 0x2218: alias("\\circ"), 0x26: alias("\\&"),
    0x5F: underscore, 0x24: dollar, 0x2021: ddagger, 0x22C4: diamond, 0x25C7: diamond, 0x25CA: diamond,
    0x212B: angstrom, 0xC5: angstrom, 0x2300: alias("\\emptyset"), 0x2205: alias("\\emptyset"),
    0x25B3: alias("\\Delta"), 0x2206: alias("\\Delta"), 0x25BD: transformed("\\Delta", mirror_y),
    0x2298: lambda w, b, em: slash_over(w, ring(w, shrink(b, 0.9), em), b, em),
    0x2295: alias("\\oplus"), 0x2297: alias("\\otimes"),
    0x2223: alias("|", "stretch"), 0x2758: alias("|", "stretch"),
    0x2266: stacked("<", "="), 0x2267: stacked(">", "="),
}
# \mathbb letters the MathWriting pool has no sample of: the plain capital with a doubled stem
for _c in "BGHJMOUVY":
    RECIPES[ord({"C": "ℂ", "H": "ℍ", "N": "ℕ", "P": "ℙ", "Q": "ℚ", "R": "ℝ", "Z": "ℤ"}.get(_c, chr(0x1D538 + ord(_c) - 65)))] = \
        blackboard(_c)


# ------------------------------------------------------------------ last resort: the font's skeleton

_SKEL = {}


def skeleton(cp, em_px=72):
    """the glyph of STIX Two Math thinned to centre lines (p3.paper's thinning and tracing), in
    unit coordinates; None if the font has no such glyph"""
    if cp in _SKEL:
        return _SKEL[cp]
    from PIL import Image, ImageDraw, ImageFont
    from p3.paper import thin, trace
    from p6.texmath import _font, texbin
    import subprocess
    import os
    path = subprocess.run([os.path.join(texbin(), "kpsewhich"), "STIXTwoMath-Regular.otf"], capture_output=True,
                          text=True).stdout.strip()
    out = None
    try:
        font = ImageFont.truetype(path, em_px)
        if font.getmask(chr(cp)).getbbox():
            im = Image.new("L", (em_px * 2, em_px * 2), 0)
            ImageDraw.Draw(im).text((em_px // 2, em_px // 3), chr(cp), fill=255, font=font)
            mask = np.asarray(im) > 128
            sk = thin(mask.astype(np.uint8))
            strokes = [s.astype(np.float64) for s in trace(sk) if len(s) >= 3]
            if strokes:
                out = strokes
    except Exception:
        out = None
    _SKEL[cp] = out
    return out


def compose(w, g, em):
    r = RECIPES.get(g["cp"])
    if r is not None and all(u in w.pool for u in getattr(r, "uses", ())):
        s = r(w, list(g["box"]), em)
        if s:
            return s, f"compose:{chr(g['cp'])}"
    sk = skeleton(g["cp"])
    if sk:
        s = fit([q + w.nprng.normal(0, 0.6, q.shape) for q in sk], list(g["box"]))
        return s, "fallback:skeleton"
    return None
