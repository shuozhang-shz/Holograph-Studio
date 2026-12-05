"""Write any LaTeX formula in imitation handwriting.

Layout comes from matplotlib's mathtext (TeX's layout rules, STIX fonts): it gives
every glyph's Unicode code point, size and position, and the rules for fraction bars
and root overbars. Each glyph is then replaced by a real handwritten trajectory of the
same symbol from MathWriting (the consistent group chosen by p1.select_symbols), fitted
into the glyph's box with small jitter; rules become hand-drawn strokes; the whole
formula gets one slant and is drawn by the page's pen model. Nothing is a font outline.

  python -m p1.formula --out runs/p1/formulas.png "\\frac{a+b}{\\sqrt{x^{2}+1}}" ...
"""
import argparse
import math
import pickle
import random
import re

import numpy as np
from matplotlib._mathtext_data import tex2uni
from matplotlib.font_manager import FontProperties
from matplotlib.mathtext import MathTextParser
from matplotlib.path import Path
from matplotlib.textpath import TextToPath
from PIL import Image, ImageDraw, ImageFont

from .page import INK, Pen

EM = 62   # font size in px at 300 dpi; capital letters come out about 41 px tall

# mathtext outputs a few code points that MathWriting labels differently
EXTRA = {0x2212: "-", 0x2217: "*", 0x2032: "\\prime", 0x2264: "\\le", 0x2265: "\\ge", 0x2260: "\\ne",
         0x2016: "\\|", 0x2223: "|", 0x22C5: "\\cdot", 0x302: "\\hat", 0x303: "\\tilde", 0x20D7: "\\vec",
         0x307: "\\dot", 0x2192: "\\rightarrow", 0x2190: "\\leftarrow", 0x2026: "...", 0x22EF: "...",
         0x2218: "\\circ", 0x00B7: "\\cdot", 0x221A: "\\sqrt", 0x222C: "\\iint", 0x2208: "\\in",
         0x2102: "\\mathbb{C}", 0x2115: "\\mathbb{N}", 0x2119: "\\mathbb{P}", 0x211A: "\\mathbb{Q}",
         0x211D: "\\mathbb{R}", 0x2124: "\\mathbb{Z}", 0x03F5: "\\epsilon", 0x03B5: "\\epsilon",
         0x7B: "\\{", 0x7D: "\\}", 0x2205: "\\emptyset", 0x2202: "\\partial", 0x2207: "\\nabla", 0x210F: "\\hbar",
         0x304: "\\overline", 0x305: "\\overline", 0x21CC: "\\rightleftharpoons"}
ELLIPSIS = {0x2026, 0x22EF}
ROOT_LIFT = True     # lift a root's bar over scripts the person writes higher than TeX (P8)
WIDTH_CAP = 1.2      # a glyph may be at most this much wider than its TeX box (P8: 1.4 before)
# flat symbols fit by width (TeX's boxes for them are taller than mathtext's: fitting by height
# drew "=" narrow and steep, like "<")
FLAT = {0x3D, 0x2212, 0x2248, 0x2261, 0x223C, 0x2192, 0x2190, 0x21D2, 0x21D4, 0x2194, 0x27F6, 0x21CC}


def label_map(labels):
    m = {}
    for name, cp in tex2uni.items():
        if "\\" + name in labels:
            m.setdefault(cp, "\\" + name)
    for cp, lab in EXTRA.items():
        if lab in labels:
            m[cp] = lab
    for lab in labels:
        if len(lab) == 1:
            m[ord(lab)] = lab
    # \mathbb{X}: TeX sets the double-struck code points (U+1D538 ..., and ℂ ℍ ℕ ℙ ℚ ℝ ℤ)
    letterlike = {"C": 0x2102, "H": 0x210D, "N": 0x2115, "P": 0x2119, "Q": 0x211A, "R": 0x211D, "Z": 0x2124}
    for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        lab = f"\\mathbb{{{c}}}"
        if lab in labels:
            m[letterlike.get(c, 0x1D538 + ord(c) - 65)] = lab
    return m


def hand_layout(shrink=0.7, sup=1.0, sub=1.0):
    """People write scripts smaller and further from the baseline than TeX sets them.
    Patch mathtext's script shrink factor (TeX: 0.7) and scale its superscript raise and
    subscript drops for the STIX font set. Process-wide; call before layout()."""
    from matplotlib import _mathtext as mt
    base = getattr(mt.STIXFontConstants, "_orig", None)
    if base is None:
        base = (mt.STIXFontConstants.sup1, mt.STIXFontConstants.sub1, mt.STIXFontConstants.sub2)
        mt.STIXFontConstants._orig = base
    mt.SHRINK_FACTOR = shrink
    mt.STIXFontConstants.sup1 = base[0] * sup
    mt.STIXFontConstants.sub1 = base[1] * sub
    mt.STIXFontConstants.sub2 = base[2] * sub


def layout(latex, em=EM):
    """Glyphs as (code point, font name, box) and rules as boxes, y pointing down."""
    prop = FontProperties(size=em, math_fontfamily="stix")
    # TextToPath gives outlines keyed by glyph index; the parser, run on the same
    # string, gives the Unicode code point of each glyph in the same order.
    info, gmap, rects = TextToPath().get_glyphs_mathtext(prop, f"${latex}$")
    parsed = MathTextParser("path").parse(f"${latex}$", dpi=72, prop=prop)[3]
    assert len(parsed) == len(info), "mathtext glyph lists differ"
    glyphs = []
    for (gid, x, y, size), g in zip(info, parsed):
        verts, codes = gmap[gid]
        v = np.asarray(verts, float)[np.asarray(codes) != Path.CLOSEPOLY]
        if len(v) == 0:
            continue
        # outlines are stored at TextToPath.FONT_SCALE, and TextToPath lays the formula
        # out at that size too (100 units per em) whatever prop says; rescale to em
        v = (v * size + (x, y)) * em / TextToPath.FONT_SCALE
        lo, hi = v.min(0), v.max(0)
        glyphs.append({"cp": g[2], "font": g[0].postscript_name, "box": [lo[0], -hi[1], hi[0], -lo[1]], "size": float(size)})
    rules = []
    for verts, codes in rects:
        v = np.asarray(verts, float)[np.asarray(codes) != Path.CLOSEPOLY] * em / TextToPath.FONT_SCALE
        lo, hi = v.min(0), v.max(0)
        rules.append([lo[0], -hi[1], hi[0], -lo[1]])
    return glyphs, rules


ENV = re.compile(r"\\begin\{([pbvBV]?)matrix\}(.*?)\\end\{\1matrix\}", re.S)
DELIMS = {"p": ("(", ")"), "b": ("[", "]"), "v": ("|", "|"), "B": ("\\{", "\\}"), "V": ("\\|", "\\|")}
DELIM_CP = {"(": 0x28, ")": 0x29, "[": 0x5B, "]": 0x5D, "|": 0x7C, "\\{": 0x7B, "\\}": 0x7D, "\\|": 0x2016}


def extent(glyphs, rules):
    boxes = [g["box"] for g in glyphs] + list(rules)
    if not boxes:
        return None
    b = np.array(boxes)
    return b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()


def shifted(glyphs, rules, dx, dy):
    g2 = [dict(g, box=[g["box"][0] + dx, g["box"][1] + dy, g["box"][2] + dx, g["box"][3] + dy]) for g in glyphs]
    return g2, [[r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy] for r in rules]


ENGINE = "mathtext"   # "tex": lay formulas out with XeLaTeX (p6.texmath), mathtext only when TeX fails


def layout_any(latex, em=EM):
    """The formula layout used by the writer: real TeX when ENGINE == "tex", else mathtext."""
    if ENGINE == "tex" and latex.strip():
        from p6.texmath import TexError, layout as tex_layout
        try:
            return tex_layout(latex, em)
        except TexError as e:
            print("TeX could not set a formula, using mathtext:", str(e)[:160], flush=True)
            try:
                return layout_any_mathtext(latex, em)
            except Exception as e2:              # neither can: leave the formula out, say so
                print("mathtext cannot either, formula left out:", latex[:80], str(e2)[:80], flush=True)
                return [], []
    return layout_any_mathtext(latex, em)


def layout_any_mathtext(latex, em=EM):
    """layout() plus matrices, which mathtext does not support: each cell is laid out on
    its own, cells go in a grid centred on the math axis, and the brackets written
    around the matrix (or implied by pmatrix, bmatrix, ...) stretch to its height."""
    m = ENV.search(latex)
    if not m:
        return layout(latex, em) if latex.strip() else ([], [])
    before, after = latex[:m.start()], latex[m.end():]
    left, right = DELIMS.get(m.group(1), (None, None))
    if left is None:
        for o, c in [("(", ")"), ("[", "]"), ("\\{", "\\}"), ("\\|", "\\|"), ("|", "|")]:
            if before.rstrip().endswith(o) and after.lstrip().startswith(c):
                before, after = before.rstrip()[:-len(o)], after.lstrip()[len(c):]
                left, right = o, c
                break
    rows = [r.split("&") for r in re.split(r"\\\\", m.group(2))]
    rows = [r for r in rows if any(c.strip() for c in r)]
    cells = [[layout_any_mathtext(c, em) for c in r] for r in rows]
    ncol = max(len(r) for r in cells)
    ext = [[extent(*c) for c in r] for r in cells]
    colw = [max((e[2] - e[0]) if e else 0 for e in (r[j] if j < len(r) else None for r in ext)) for j in range(ncol)]
    asc = [max([-e[1] for e in r if e] + [0.5 * em]) for r in ext]
    desc = [max([e[3] for e in r if e] + [0.1 * em]) for r in ext]
    gap_x, gap_y = 0.9 * em, 0.35 * em
    total_h = sum(asc) + sum(desc) + gap_y * (len(rows) - 1)
    top = -0.25 * em - total_h / 2                     # centre on the math axis
    pad = 0.45 * em if left else 0.0
    glyphs, rules = [], []
    y = top
    for r, (cr, er) in enumerate(zip(cells, ext)):
        y += asc[r]
        x = pad
        for j in range(ncol):
            if j < len(cr) and er[j]:
                g, rl = shifted(*cr[j], x + (colw[j] - (er[j][2] - er[j][0])) / 2 - er[j][0], y)
                for gg in g:
                    gg["cell"] = (r, j)
                glyphs += g
                rules += rl
            x += colw[j] + gap_x
        y += desc[r] + gap_y
    width = sum(colw) + gap_x * (ncol - 1) + 2 * pad
    for d, x0 in ((left, 0.0), (right, width - 0.32 * em)):
        if d:
            glyphs.append({"cp": DELIM_CP[d], "font": "STIXSizeMatrix",
                           "box": [x0, top - 0.12 * em, x0 + 0.32 * em, top + total_h + 0.12 * em]})
    # a script right after the matrix belongs to it: set it against its corner
    sm = re.match(r"\s*([\^_])(\{(?:[^{}]|\{[^{}]*\})*\}|\\?\w)", after)
    if sm:
        sg, sr = layout(f"{{}}{sm.group(1)}{sm.group(2)}", em)
        e = extent(sg, sr)
        if e:
            bottom = top + total_h
            dy = (top + 0.3 * total_h - e[3]) if sm.group(1) == "^" else (bottom - 0.3 * total_h - e[1])
            sg, sr = shifted(sg, sr, width + 0.05 * em - e[0], dy)
            glyphs, rules = glyphs + sg, rules + sr
        after = after[sm.end():]
    pieces = [layout_any_mathtext(before, em), (glyphs, rules), layout_any_mathtext(after, em)]
    out_g, out_r, cursor = [], [], 0.0
    for g, rl in pieces:
        e = extent(g, rl)
        if e is None:
            continue
        g, rl = shifted(g, rl, cursor - e[0] + (0.22 * em if out_g else 0), 0)
        out_g += g
        out_r += rl
        cursor = extent(g, rl)[2]
    return out_g, out_r


def merge_roots(glyphs, rules, em):
    """A handwritten root is one stroke: radical plus overbar. Join each radical glyph
    with the rule that starts at its top right, and drop that rule."""
    used = set()
    for g in glyphs:
        if g["cp"] != 0x221A:
            continue
        x0, y0, x1, y1 = g["box"]
        # the overbar is the rule closest to the radical's top right corner (a small fraction's bar
        # under the root can also lie within reach)
        cand = [(abs(r[0] - x1) + abs(r[1] - y0), i) for i, r in enumerate(rules)
                if i not in used and abs(r[0] - x1) < 0.25 * em and abs(r[1] - y0) < 0.25 * em]
        if cand:
            i = min(cand)[1]
            r = rules[i]
            g["box"] = [x0, min(y0, r[1]), max(x1, r[2]), y1]
            g["stretch"] = True
            g["root_x"] = x1                           # where the radical ends and the overbar starts
            used.add(i)
    return [r for i, r in enumerate(rules) if i not in used]


def join_words(glyphs, pool):
    """Upright letters spelling an operator name the pool has a joined sample of ("word:cos")
    become one glyph over their union box."""
    words = [k[5:] for k in pool if k.startswith("word:")]
    if not words:
        return glyphs
    out, i = [], 0
    while i < len(glyphs):
        hit = None
        for w in words:
            run = glyphs[i:i + len(w)]
            if len(run) == len(w) and all(g["cp"] == ord(c) and "Italic" not in g["font"] for g, c in zip(run, w)):
                nxt = glyphs[i + len(w)] if i + len(w) < len(glyphs) else None
                prv = glyphs[i - 1] if i > 0 else None
                part_of_longer = lambda h: h is not None and chr(h["cp"]).isalpha() and "Italic" not in h["font"] \
                    and abs(h["box"][3] - run[0]["box"][3]) < 0.2 * (run[0]["box"][3] - run[0]["box"][1] + 1e-6) * 3
                if part_of_longer(nxt) or part_of_longer(prv):
                    continue                            # "cosh", "arcsin": not the joined word cos / sin
                hit = w
                break
        if hit:
            run = glyphs[i:i + len(hit)]
            box = [min(g["box"][0] for g in run), min(g["box"][1] for g in run),
                   max(g["box"][2] for g in run), max(g["box"][3] for g in run)]
            out.append(dict(run[0], word=hit, box=box))
            i += len(hit)
        else:
            out.append(glyphs[i])
            i += 1
    return out


class Writer:
    def __init__(self, symbols, seed=0, slant=0.12, jitter=1.0, synth_root=False):
        """synth_root: draw a root as one pen stroke built to fit (lead-in, down, up, overbar)
        instead of stretching a handwritten radical sample, whose check mark distorts when the
        radicand is tall (a fraction under the root)."""
        self.synth_root = synth_root
        self.pool = symbols
        self.map = label_map(set(symbols))
        self.rng = random.Random(seed)
        self.nprng = np.random.default_rng(seed)
        self.slant = slant
        self.jitter = jitter

    def strokes(self, latex, em=EM):
        """Handwritten strokes (list of (N, 2) arrays, y down) and any symbols with no
        handwritten sample."""
        glyphs, rules = layout_any(latex, em)
        return self.draw(glyphs, rules, em)

    def draw(self, glyphs, rules, em=EM, slant=True):
        """Handwriting for laid-out glyphs and rules (from TeX, mathtext, or a figure's labels):
        (strokes, missing)."""
        self.last_labels = []
        self.last_boxes = []
        self.last_src = []          # per glyph: (code point, "pool:<label>" | "special:<what>" | "compose:<what>" | "missing")
        rules = merge_roots(glyphs, rules, em)
        tag_fractions(glyphs, rules, em)
        loose = getattr(self, "loose", None)
        bars = loosen_fractions(glyphs, rules, em, loose, self.rng) if loose else None
        if loose:
            loosen_structures(glyphs, rules, em, loose, self.rng)
        # a hand's root bar clears what is under it: after the scripts were moved to the person's
        # size and height (loosen_structures), lift any bar a raised script would now touch
        for g in glyphs:
            if g["cp"] == 0x221A and "root_x" in g:
                inner = [h for h in glyphs if h is not g and h["box"][0] >= g["root_x"] - 0.05 * em
                         and h["box"][2] <= g["box"][2] + 0.05 * em]
                if inner:
                    top = min(h["box"][1] for h in inner)
                    if g["box"][1] > top - 0.1 * em and ROOT_LIFT:
                        b = list(g["box"])
                        b[1] = top - 0.1 * em
                        g["box"] = b
        out, missing = [], []
        j = self.jitter
        glyphs = join_words(glyphs, self.pool)
        spans = []                                      # per glyph: (fraction part, first stroke)
        for g in glyphs:
            spans.append((g.get("_frac"), len(out)))
            if "word" in g:                            # cos, sin as the person writes them: one joined word
                sample = self.pool["word:" + g["word"]][self.rng.randrange(len(self.pool["word:" + g["word"]]))]
                p = np.concatenate(sample)
                lo, hi = p.min(0), p.max(0)
                w, h = max(hi[0] - lo[0], 1e-6), max(hi[1] - lo[1], 1e-6)
                x0, y0, x1, y1 = g["box"]
                k = min((y1 - y0) / h, 1.25 * (x1 - x0) / w)
                if loose:
                    k *= math.exp(self.rng.gauss(0, loose["glyph_size_sd"]))
                cx = x0 + 0.5 * w * k                   # left-aligned, bottom on the baseline
                cy = y1 - 0.5 * h * k
                drawn = [(st - (lo + hi) / 2) * k + (cx, cy) for st in sample]
                out += drawn
                self.last_labels.append("word:" + g["word"])
                self.last_src.append((g["cp"], "pool:word:" + g["word"]))
                P_ = np.concatenate(drawn)
                self.last_boxes.append({"label": "word:" + g["word"], "size": g.get("size", 1.0), "cell": g.get("cell"),
                                        "tex_box": list(g["box"]),
                                        "box": (P_[:, 0].min(), P_[:, 1].min(), P_[:, 0].max(), P_[:, 1].max())})
                continue
            if g["cp"] in (0x308, 0x307, 0x20DB) and self.map.get(g["cp"]) not in self.pool and "." in self.pool:
                n = {0x307: 1, 0x308: 2, 0x20DB: 3}[g["cp"]]      # \dot, \ddot, \dddot: small dots over the letter
                x0, y0, x1, y1 = g["box"]
                for k in range(n):
                    cx = x0 + (x1 - x0) * (k + 0.5) / n + self.rng.uniform(-0.02, 0.02) * em
                    dot = self.pool["."][self.rng.randrange(len(self.pool["."]))]
                    p = np.concatenate(dot)
                    lo, hi = p.min(0), p.max(0)
                    k_ = 0.07 * em / max((hi - lo).max(), 1e-6)
                    out += [(st - (lo + hi) / 2) * k_ + (cx, (y0 + y1) / 2) for st in dot]
                self.last_src.append((g["cp"], "special:dots"))
                continue
            if g["cp"] in ELLIPSIS and "." in self.pool:
                # three handwritten dots spread over the ellipsis box
                x0, y0, x1, y1 = g["box"]
                for k in range(3):
                    cx = x0 + (x1 - x0) * (k + 0.5) / 3 + self.rng.uniform(-0.02, 0.02) * em
                    dot = self.pool["."][self.rng.randrange(len(self.pool["."]))]
                    p = np.concatenate(dot)
                    lo, hi = p.min(0), p.max(0)
                    k_ = 0.08 * em / max((hi - lo).max(), 1e-6)
                    out += [(st - (lo + hi) / 2) * k_ + (cx, (y0 + y1) / 2) for st in dot]
                self.last_src.append((g["cp"], "special:ellipsis"))
                continue
            if g["cp"] in (0x25A1, 0x220E, 0x25FB, 0x25A0, 0x25FD):     # end of proof: a small square drawn in one go
                x0, y0, x1, y1 = g["box"]
                sq = 0.8 * min(x1 - x0, y1 - y0)
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                cs = [(-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5), (-.45, -.5)]
                cs = [(cx + (a + self.rng.gauss(0, 0.04)) * sq, cy + (b + self.rng.gauss(0, 0.04)) * sq) for a, b in cs]
                path = np.concatenate([np.linspace(cs[k], cs[k + 1], 8, endpoint=k == 3) for k in range(4)])
                out.append(path)
                self.last_labels.append("\\square")
                self.last_src.append((g["cp"], "special:square"))
                continue
            if g["cp"] in (0x2216, 0x29F5) and self.map.get(g["cp"]) not in self.pool:   # set minus: one slanted stroke
                x0, y0, x1, y1 = g["box"]
                t = np.linspace(0, 1, 8)[:, None]
                a = np.array([x0, y0]) + self.nprng.normal(0, 0.01 * em, 2)
                b = np.array([x1, y1]) + self.nprng.normal(0, 0.01 * em, 2)
                out.append(a + (b - a) * t + self.nprng.normal(0, 0.003 * em, (8, 2)))
                self.last_labels.append("\\setminus")
                self.last_src.append((g["cp"], "special:setminus"))
                continue
            if g["cp"] in (0x2191, 0x2193) and self.map.get(g["cp"]) not in self.pool:   # gas / precipitate arrow
                x0, y0, x1, y1 = g["box"]
                cx, h = (x0 + x1) / 2 + self.rng.gauss(0, 0.01) * em, y1 - y0
                tip, tail = (y0, y1) if g["cp"] == 0x2191 else (y1, y0)
                sgn = 1 if g["cp"] == 0x2191 else -1
                shaft = np.stack([np.full(8, cx) + self.nprng.normal(0, 0.004 * em, 8), np.linspace(tail, tip, 8)], 1)
                hw = 0.28 * h
                head = np.array([[cx - hw, tip + sgn * 0.35 * h], [cx, tip], [cx + hw, tip + sgn * 0.35 * h]])
                head += self.nprng.normal(0, 0.01 * em, head.shape)
                out += [shaft, head]
                self.last_labels.append("\\uparrow")
                self.last_src.append((g["cp"], "special:uparrow"))
                continue
            if self.synth_root and g["cp"] == 0x221A and "root_x" in g:
                out.extend(self._root(g, em))
                self.last_labels.append("\\sqrt")
                self.last_src.append((g["cp"], "special:sqrt"))
                continue
            lab = self.map.get(g["cp"])
            if lab is None or lab not in self.pool:
                from p7.compose import RECIPES, compose
                if g["cp"] in RECIPES:                        # P7: built from the pool's own strokes
                    got = compose(self, g, em)
                    if got and got[1].startswith("compose"):
                        out += got[0]
                        self.last_labels.append(got[1])
                        self.last_src.append((g["cp"], got[1]))
                        P_ = np.concatenate(got[0])
                        self.last_boxes.append({"label": got[1], "size": g.get("size", 1.0), "cell": g.get("cell"),
                                                "tex_box": list(g["box"]),
                                                "box": (P_[:, 0].min(), P_[:, 1].min(), P_[:, 0].max(), P_[:, 1].max())})
                        continue
            alt_used = False
            if (lab is None or lab not in self.pool) and g.get("alt_cp"):    # \mathbb, \mathcal ...: the plain letter
                lab = self.map.get(g["alt_cp"])
                alt_used = True
            if (lab is None or lab not in self.pool) and getattr(self, "fallback", None):
                sample = self.fallback(chr(g["cp"]))          # e.g. Chinese in \text{}: the page's own characters
                if sample:
                    self.pool["fb:" + chr(g["cp"])] = [sample]
                    lab = "fb:" + chr(g["cp"])
            if lab is None or lab not in self.pool:
                from p7.compose import compose
                got = compose(self, g, em)                    # P7: built from the pool's strokes, or the font's skeleton
                if got:
                    drawn, how = got
                    out += drawn
                    self.last_labels.append(how)
                    self.last_src.append((g["cp"], how))
                    if drawn:
                        P_ = np.concatenate(drawn)
                        self.last_boxes.append({"label": how, "size": g.get("size", 1.0), "cell": g.get("cell"),
                                                "tex_box": list(g["box"]),
                                                "box": (P_[:, 0].min(), P_[:, 1].min(), P_[:, 0].max(), P_[:, 1].max())})
                    continue
                missing.append(chr(g["cp"]))
                self.last_src.append((g["cp"], "missing"))
                continue
            self.last_labels.append(lab)
            self.last_src.append((g["cp"], ("alias:" if alt_used and not lab.startswith("fb:") else "pool:") + lab))
            sample = self.pool[lab][self.rng.randrange(len(self.pool[lab]))]
            p = np.concatenate(sample)
            lo, hi = p.min(0), p.max(0)
            w, h = max(hi[0] - lo[0], 1e-6), max(hi[1] - lo[1], 1e-6)
            x0, y0, x1, y1 = g["box"]
            bw, bh = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
            if g.get("stretch") or g["font"].startswith("STIXSize"):
                kx, ky = bw / w, bh / h                       # roots and big delimiters stretch
            elif bh < 0.2 * em and bw < 0.2 * em:
                kx = ky = max(bw, bh) / max(w, h)             # dots
            elif g["cp"] in (0x2F, 0x5C):                 # a slash is as tall as its box, whatever its width
                ky = bh / h
                kx = min(ky, 1.8 * bw / w)
            elif bh < 0.22 * em or g["cp"] in FLAT:
                kx = ky = bw / w                              # flat: minus, equals, arrows
            elif lab in getattr(self, "label_scale", {}):  # the person's own size for this symbol (p3.words)
                kx = ky = min(bh / h * self.label_scale[lab], 1.2 * bw / w)
            else:                                       # wider than TeX's box by at most 20%: no running into the neighbours
                kx = ky = min(bh / h, WIDTH_CAP * bw / w)
            if loose:
                s = math.exp(self.rng.gauss(0, loose["glyph_size_sd"]))
                cx = (x0 + x1) / 2 + self.rng.gauss(0, loose["glyph_pos_sd"]) * em
                cy = (y0 + y1) / 2 + self.rng.gauss(0, loose["glyph_pos_sd"]) * em
            else:
                s = self.rng.uniform(1 - 0.05 * j, 1 + 0.05 * j)
                cx = (x0 + x1) / 2 + self.rng.uniform(-0.02, 0.02) * em * j
                cy = (y0 + y1) / 2 + self.rng.uniform(-0.02, 0.02) * em * j
            th = math.radians(self.rng.uniform(-2.0, 2.0) * j)
            rot = np.array([[math.cos(th), math.sin(th)], [-math.sin(th), math.cos(th)]])
            drawn = []
            for st in sample:
                q = (st - (lo + hi) / 2) * (kx * s, ky * s)
                drawn.append(q @ rot + (cx, cy))
            out += drawn
            P_ = np.concatenate(drawn)
            self.last_boxes.append({"label": lab, "size": g.get("size", 1.0), "cell": g.get("cell"),
                                    "tex_box": list(g["box"]),
                                    "box": (P_[:, 0].min(), P_[:, 1].min(), P_[:, 0].max(), P_[:, 1].max())})
        fit_fractions(out, spans, rules, em)
        for k, (x0, y0, x1, y1) in enumerate(rules):
            n = 12
            t = np.linspace(-0.02, 1.02, n)
            bend = self.rng.uniform(-0.02, 0.02) * em * np.sin(np.pi * t) + self.nprng.normal(0, 0.15, n).cumsum() * 0.3
            y = (y0 + y1) / 2 + bend + self.rng.uniform(-0.6, 0.6) * (t - 0.5) * 2
            if bars and k in bars:                  # the user's bar: ends uneven, tilted
                L = x1 - x0
                x0 += self.rng.gauss(0, loose["bar_end_sd"]) * L
                x1 += self.rng.gauss(0, loose["bar_end_sd"]) * L
                tilt = math.tan(math.radians(self.rng.gauss(loose["bar_tilt_mean"], loose["bar_tilt_sd"])))
                lim = 0.8 * bars[k] / max((x1 - x0) / 2, 1e-6)    # the ends must not touch the numerator or denominator
                tilt = max(-lim, min(lim, tilt))
                y = y + tilt * (x1 - x0) * (t - 0.5)
            out.append(np.stack([x0 + (x1 - x0) * t, y], 1))
        # one slant for the whole formula, leaning right around the baseline (y = 0)
        if slant:
            out = [np.stack([q[:, 0] - self.slant * q[:, 1], q[:, 1]], 1) for q in out]
        return out, missing


def tag_fractions(glyphs, rules, em):
    """g["_frac"] = (bar index, 0 numerator / 1 denominator) for the glyphs of every fraction with
    no fraction inside it, from TeX's boxes (before anything is loosened)"""
    for g in glyphs:
        g.pop("_frac", None)
    for k, (x0, y0, x1, y1) in enumerate(rules):
        L = x1 - x0
        if L < 0.3 * em:
            continue
        by = (y0 + y1) / 2
        lo, hi = x0 + 0.02 * L, x1 - 0.02 * L
        if any(k2 != k and r[2] - r[0] >= 0.3 * em and lo <= (r[0] + r[2]) / 2 <= hi and abs((r[1] + r[3]) / 2 - by) < 1.6 * em
               for k2, r in enumerate(rules)):
            continue

        def own(g, above):
            cx = (g["box"][0] + g["box"][2]) / 2
            gy = g["box"][3] if above else g["box"][1]
            for k2, r in enumerate(rules):
                if k2 != k and r[0] <= cx <= r[2]:
                    ry = (r[1] + r[3]) / 2
                    if (above and gy <= ry < by) or (not above and by < ry <= gy):
                        return False
            return True
        inside = [g for g in glyphs if lo <= (g["box"][0] + g["box"][2]) / 2 <= hi]
        num = [g for g in inside if by - 1.6 * em <= g["box"][3] <= by + 0.05 * em and own(g, True)]
        den = [g for g in inside if by - 0.05 * em <= g["box"][1] <= by + 1.6 * em and own(g, False)]
        if num and den:
            for part, side in ((num, 0), (den, 1)):
                for g in part:
                    g["_frac"] = (k, side)


def fit_fractions(out, spans, rules, em):
    """A numerator or denominator written wider than its bar (handwritten digits are wider than
    TeX's, up to WIDTH_CAP each) is drawn a little narrower, under the bar: as wide as it was it ran
    into the parentheses around the fraction and out from under the bar (P12: exp(4730 / 8.314x298)).
    out: the strokes; spans: [(g["_frac"] or None, first stroke index)] per glyph, in order."""
    ends = [a for _, a in spans[1:]] + [len(out)]
    parts = {}
    for (tag, a), b in zip(spans, ends):
        if tag is not None:
            parts.setdefault(tag, []).extend(range(a, b))
    for (k, _), idx in parts.items():
        if not idx:
            continue
        x0, _, x1, _ = rules[k]
        L = x1 - x0
        P = np.concatenate([out[i] for i in idx])
        X0, X1 = P[:, 0].min(), P[:, 0].max()
        want = 0.96 * L
        if X1 - X0 <= want:
            continue
        s = max(want / (X1 - X0), 0.7)
        c = (X0 + X1) / 2
        c = min(max(c, x0 + 0.5 * s * (X1 - X0)), x1 - 0.5 * s * (X1 - X0))   # under the bar
        for i in idx:
            q = out[i].copy()
            q[:, 0] = c + (q[:, 0] - (X0 + X1) / 2) * s
            out[i] = q


def loosen_fractions(glyphs, rules, em, loose, rng):
    """Move each fraction's numerator and denominator as groups the way the user writes them
    (p3.fractions): off-centre horizontally, closer to the bar. Glyph boxes are changed in place;
    returns {rule index: smallest gap to its numerator or denominator} for the fraction bars."""
    bars = {}
    for k, (x0, y0, x1, y1) in enumerate(rules):
        L = x1 - x0
        if L < 0.3 * em:
            continue
        by = (y0 + y1) / 2
        lo, hi = x0 + 0.02 * L, x1 - 0.02 * L     # strictly over the bar: a neighbouring limit's subscript is not part of it
        # a fraction with another fraction inside it stays as TeX set it (moving its parts would tear
        # the inner bar away from its own numerator and denominator); the inner one is loosened
        inner = [k2 for k2, r in enumerate(rules) if k2 != k and r[2] - r[0] >= 0.3 * em and lo <= (r[0] + r[2]) / 2 <= hi
                 and abs((r[1] + r[3]) / 2 - by) < 1.6 * em]
        if inner:
            continue
        num = [g for g in glyphs if lo <= (g["box"][0] + g["box"][2]) / 2 <= hi and by - 1.6 * em <= g["box"][3] <= by + 0.05 * em]
        den = [g for g in glyphs if lo <= (g["box"][0] + g["box"][2]) / 2 <= hi and by - 0.05 * em <= g["box"][1] <= by + 1.6 * em]
        # only what belongs to this bar: no other bar between the glyph and this one
        def own(g, above):
            cx = (g["box"][0] + g["box"][2]) / 2
            gy = g["box"][3] if above else g["box"][1]
            for k2, r in enumerate(rules):
                if k2 == k or not (r[0] <= cx <= r[2]):
                    continue
                ry = (r[1] + r[3]) / 2
                if (above and gy <= ry < by) or (not above and by < ry <= gy):
                    return False
            return True
        num = [g for g in num if own(g, True)]
        den = [g for g in den if own(g, False)]
        if not num or not den:
            continue
        gaps = []
        for part, above in ((num, True), (den, False)):
            top = min(g["box"][1] for g in part)
            bot = max(g["box"][3] for g in part)
            h = max(bot - top, 1e-6)
            gap = (by - bot) if above else (top - by)
            want = max(0.15, rng.gauss(loose["gap_mean"], loose["gap_sd"])) * h
            dy = (gap - want) * (1 if above else -1)
            gx0, gx1 = min(g["box"][0] for g in part), max(g["box"][2] for g in part)
            # off-centre by a share of the bar, but a short numerator over a long denominator is still
            # written near the middle: the scale is the bar or 1.5x the part's own width (>= 1 em)
            dx = rng.gauss(0, loose["off_sd"]) * min(L, max(1.5 * (gx1 - gx0), em))
            # not out from under the bar into a neighbour (a sum's limits, the next term)
            dx = min(max(dx, x0 - 0.06 * L - gx0), x1 + 0.06 * L - gx1) if gx1 - gx0 < L else 0.0
            for g in part:
                b = g["box"]
                g["box"] = (b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy)
            gaps.append(want)
        bars[k] = min(gaps)
    return bars


def loosen_structures(glyphs, rules, em, loose, rng):
    """Scripts and matrices the way the user writes them (p3.formula_loose): scripts smaller,
    a little further from their base, subscripts hardly lowered; matrix cells not quite aligned.
    Glyph boxes (and rules right of a moved script) are changed in place."""
    if not glyphs:
        return
    big = max(g.get("size", 1.0) for g in glyphs)
    # glyphs that are small for other reasons are not scripts: roots and what is under them,
    # numerators and denominators (fractions are set small inside roots), matrix cells
    excl = set()
    for k, g in enumerate(glyphs):
        if g["cp"] == 0x221A:
            excl.add(k)
            for k2, b in enumerate(glyphs):
                if g["box"][0] <= (b["box"][0] + b["box"][2]) / 2 <= g["box"][2] and b["box"][1] >= g["box"][1] - 0.05 * em:
                    excl.add(k2)
    for r in rules:
        for k2, b in enumerate(glyphs):
            if r[0] - 0.05 * em <= (b["box"][0] + b["box"][2]) / 2 <= r[2] + 0.05 * em and \
                    (abs(b["box"][3] - r[1]) < 1.2 * em or abs(b["box"][1] - r[3]) < 1.2 * em):
                excl.add(k2)
    # --- scripts: a run of small glyphs right after a full-size base
    order = [i for i in sorted(range(len(glyphs)), key=lambda i: glyphs[i]["box"][0]) if i not in excl]
    done_runs = []
    i = 0
    while i < len(order):
        g = glyphs[order[i]]
        if g.get("size", big) >= 0.85 * big or g.get("cell") is not None or any(order[i] in r_ for r_ in done_runs):
            i += 1
            continue
        run = [order[i]]
        while i + 1 < len(order) and glyphs[order[i + 1]].get("size", big) < 0.85 * big:
            i += 1
            run.append(order[i])
        i += 1
        # everything small between the run's start and the next full-size glyph belongs to the same
        # script, roots and what is under them included (e^{-a/\sqrt{1-b^2}}): it moves as one
        nxt_x = glyphs[order[i]]["box"][0] if i < len(order) else float("inf")
        x0r = min(glyphs[k]["box"][0] for k in run)
        side = (glyphs[run[0]]["box"][1] + glyphs[run[0]]["box"][3]) / 2
        for k2, b in enumerate(glyphs):
            c = (b["box"][0] + b["box"][2]) / 2
            if k2 not in run and b.get("size", big) < 0.9 * big and x0r <= c < nxt_x and \
                    abs((b["box"][1] + b["box"][3]) / 2 - side) < 1.5 * em and b.get("cell") is None:
                run.append(k2)
        done_runs.append(set(run))
        x0 = min(glyphs[k]["box"][0] for k in run)
        x1r = max(glyphs[k]["box"][2] for k in run)
        # a full-size glyph right above or below the run: these are limits (lim, sum, int), not scripts
        if any(b.get("size", big) >= 0.85 * big and b["box"][0] < x1r - 0.05 * em and b["box"][2] > x0 + 0.05 * em
               for k3, b in enumerate(glyphs) if k3 not in run):
            continue
        bases = [b for k3, b in enumerate(glyphs) if k3 not in excl and b.get("size", big) >= 0.85 * big and b["box"][2] <= x0 + 0.1 * em
                 and x0 - b["box"][2] < 0.4 * em]
        if not bases:
            continue                                       # limits under a big operator etc.
        base = max(bases, key=lambda b: b["box"][2])
        bh = base["box"][3] - base["box"][1]
        if bh <= 0:
            continue
        top = min(glyphs[k]["box"][1] for k in run)
        bot = max(glyphs[k]["box"][3] for k in run)
        if top >= base["box"][3] or bot <= base["box"][1]:
            continue                                       # wholly below or above: a limit, not a script
        mid = (base["box"][1] + base["box"][3]) / 2
        x1_old = max(glyphs[k]["box"][2] for k in run)
        # a run can hold a subscript and a superscript on the same base (x_0^1): each its own way
        cy = lambda k: (glyphs[k]["box"][1] + glyphs[k]["box"][3]) / 2
        parts = [[k for k in run if cy(k) < mid], [k for k in run if cy(k) >= mid]]
        new_right = x1_old
        for sup, part in ((True, parts[0]), (False, parts[1])):
            if not part:
                continue
            top = min(glyphs[k]["box"][1] for k in part)
            bot = max(glyphs[k]["box"][3] for k in part)
            x0p = min(glyphs[k]["box"][0] for k in part)
            p = loose["sup"] if sup else loose["sub"]
            f = max(0.55, min(1.1, rng.gauss(p["scale"], p["scale_sd"])))
            ax, ay = (x0p, bot) if sup else (x0p, top)        # scale about the corner nearest the base
            # then put the script where the user puts it relative to its base: its bottom raise and its
            # gap to the base, in base heights (p3.formula_loose medians)
            new_bot = ay + (bot - ay) * f
            if sup or not parts[0]:
                want_bot = base["box"][3] - rng.gauss(p["raise"], p["raise_sd"]) * bh
            else:                                           # under a superscript: keep it below the base's middle
                want_bot = max(base["box"][3] - rng.gauss(p["raise"], p["raise_sd"]) * bh, mid + (bot - top) * f)
            dy = want_bot - new_bot
            dx = base["box"][2] + max(-0.05, rng.gauss(p["gap"], p["gap_sd"])) * bh - x0p
            for k in part:
                b = glyphs[k]["box"]
                glyphs[k]["box"] = (ax + (b[0] - ax) * f + dx, ay + (b[1] - ay) * f + dy,
                                    ax + (b[2] - ax) * f + dx, ay + (b[3] - ay) * f + dy)
            new_right = max(new_right, max(glyphs[k]["box"][2] for k in part)) if part else new_right
        shift = max(glyphs[k]["box"][2] for k in run) - x1_old
        for k2, g2 in enumerate(glyphs):                  # what follows moves with the script
            if k2 not in run and g2["box"][0] >= x1_old - 0.02 * em:
                b = g2["box"]
                g2["box"] = (b[0] + shift, b[1], b[2] + shift, b[3])
        for r in rules:
            if r[0] >= x1_old - 0.02 * em:
                r[0] += shift
                r[2] += shift
    # --- roots: remember how high the content under each root reaches, so the bar can sit just above it
    for g in glyphs:
        if g["cp"] == 0x221A and "root_x" in g:
            inside = [b["box"] for b in glyphs if b is not g and g["root_x"] - 0.05 * em <= (b["box"][0] + b["box"][2]) / 2 <= g["box"][2]
                      and b["box"][1] >= g["box"][1] - 0.05 * em]
            if inside:
                g["content_top"] = min(b[1] for b in inside)
                g["content_right"] = max(b[2] for b in inside)
                g["content_bottom"] = max(b[3] for b in inside)
    # --- matrices: every cell a little off the grid
    offs = {}
    for g in glyphs:
        c = g.get("cell")
        if c is None:
            continue
        if c not in offs:
            offs[c] = (rng.gauss(0, loose["cell_dx_sd"]) * em, rng.gauss(0, loose["cell_dy_sd"]) * em)
        dx, dy = offs[c]
        b = g["box"]
        g["box"] = (b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy)


def _root_stroke(self, g, em):
    """A handwritten root as 1-2 pen strokes: lead-in tick, down to the bottom, a slightly curved
    rise, a rounded turn into the overbar (or a pen lift and a separate bar, 30%), the bar rising
    or sagging a little and overshooting. Every proportion is drawn at random and the whole path
    carries a smooth random-walk tremor, so no two roots are alike."""
    r, nr = self.rng, self.nprng
    x0, y0, x1, y1 = g["box"]
    h = y1 - y0
    loose = getattr(self, "loose", None)
    if loose:                                   # the user's root: lower, narrow tick (p3.formula_loose)
        if "content_bottom" in g:               # the tick ends near the content's bottom, not far below it
            y1 = min(y1, g["content_bottom"] + r.gauss(0.06, 0.04) * h)
        if "content_top" in g:                  # bar a little above the content, as the user leaves it
            c = max(0.08, min(0.32, r.gauss(loose["root_clear"], 0.06)))
            y0 = max(y0, min((g["content_top"] - c * y1) / (1 - c), g["content_top"] - 0.04 * em))
        else:
            y0 = y1 - max(0.66, min(0.95, r.gauss(loose["root_h"], 0.06))) * h
        h = y1 - y0
        cw = max(0.15, min(0.6, r.gauss(loose["root_tick"], 0.08))) * h   # narrow tick from the same start
    else:
        cw = max(min(g["root_x"] - x0, 0.6 * h), 0.25 * em) * r.uniform(0.85, 1.1)
    lead = (x0 + r.uniform(-0.03, 0.03) * em, y0 + r.uniform(0.52, 0.70) * h)
    knee = (x0 + r.uniform(0.10, 0.22) * cw, y0 + r.uniform(0.45, 0.60) * h)
    bottom = (x0 + r.uniform(0.38, 0.55) * cw, y1 + r.uniform(-0.03, 0.04) * em)
    top = (x0 + cw * r.uniform(0.95, 1.08), y0 + r.uniform(-0.02, 0.03) * em)
    end = (x1 + r.uniform(-0.02, 0.08) * em, top[1] + r.uniform(-0.05, 0.03) * em)
    if loose:                                   # the bar sags to the right, ends just past the content
        ex = g.get("content_right", x1) + r.gauss(loose["root_over"], 0.05) * h
        ey = top[1] + math.tan(math.radians(r.gauss(loose["root_tilt"], 2.5))) * (ex - top[0])
        if "content_top" in g:                  # a long bar sags less: it stays above the content
            ey = min(ey, g["content_top"] - 0.10 * h)
        end = (ex, ey)

    def seg(a, b, bulge=0.0, n=None):
        a, b = np.array(a), np.array(b)
        d = b - a
        L = np.hypot(*d)
        n = n or max(4, int(L / (0.03 * em)))
        t = np.linspace(0, 1, n + 1)[1:, None]
        nrm = np.array([-d[1], d[0]]) / max(L, 1e-6)
        return a + d * t + nrm * (bulge * L * 4 * t * (1 - t))

    rise = seg(bottom, top, r.uniform(-0.06, 0.03))
    check = np.concatenate([np.array([lead]), seg(lead, knee), seg(knee, bottom, r.uniform(-0.05, 0.05)), rise])
    bar = seg(top, end, r.uniform(-0.03, 0.03))

    def tremor(p, amp):
        w = nr.normal(0, 1, (len(p), 2)).cumsum(0)
        w -= np.linspace(w[0], w[-1], len(p))              # keep the end points where they are
        k = max(np.abs(w).max(), 1e-6)
        return p + w / k * amp
    amp = 0.012 * em
    if r.random() < 0.3:                                   # pen lift: the bar as its own stroke
        gap = np.array([r.uniform(-0.01, 0.04), r.uniform(-0.03, 0.01)]) * em
        return [tremor(check, amp), tremor(bar + gap, amp)]
    # one stroke: round the corner between the rise and the bar
    c = np.array(top)
    corner = [c + (rise[-3] - c) * 0.5, c + (bar[1] - c) * 0.3]
    return [tremor(np.concatenate([check[:-2], np.array(corner), bar[1:]]), amp)]


Writer._root = _root_stroke


def draw(strokes, pen_width=4.0, pad=24, seed=0):
    """Grayscale image, ink dark on white."""
    p = np.concatenate(strokes)
    lo, hi = p.min(0) - pad, p.max(0) + pad
    size = (int(hi[0] - lo[0]) + 1, int(hi[1] - lo[1]) + 1)
    pen = Pen(pen_width, seed, size)
    for q in strokes:
        pen.stroke(q - lo)
    a = pen.alpha().astype(np.float32) / 255.0
    rgb = np.full((size[1], size[0], 3), 255, np.float32)
    rgb = rgb * (1 - a[..., None]) + np.array(INK, np.float32) * a[..., None]
    return Image.fromarray(rgb.astype(np.uint8))


def sheet(rows, width=1600):
    """rows: list of (caption, image). Captions above, images scaled down to fit."""
    font = ImageFont.load_default()
    imgs = []
    for cap, im in rows:
        k = min(1.0, (width - 20) / im.width)
        imgs.append((cap, im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)))
    H = sum(im.height + 22 for _, im in imgs) + 10
    out = Image.new("RGB", (width, H), "white")
    d = ImageDraw.Draw(out)
    y = 5
    for cap, im in imgs:
        d.text((10, y), cap[:200], fill=(120, 120, 120), font=font)
        out.paste(im, (10, y + 16))
        y += im.height + 22
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="data/p1/mw_symbols_all.pkl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n", type=int, default=1, help="samples per formula")
    ap.add_argument("--slant", type=float, default=0.12, help="extra shear; 0 keeps a real writer's own slant")
    ap.add_argument("--shrink", type=float, default=0.7)
    ap.add_argument("--sup", type=float, default=1.0)
    ap.add_argument("--sub", type=float, default=1.0)
    ap.add_argument("latex", nargs="+")
    args = ap.parse_args()
    hand_layout(args.shrink, args.sup, args.sub)
    w = Writer(pickle.load(open(args.symbols, "rb")), args.seed, slant=args.slant)
    rows = []
    for latex in args.latex:
        for k in range(args.n):
            st, missing = w.strokes(latex)
            cap = latex + (f"   [no handwriting for: {' '.join(sorted(set(missing)))}]" if missing else "")
            rows.append((cap, draw(st, seed=args.seed + k)))
    sheet(rows).save(args.out)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
