"""P1 page compositor: every glyph is a pen trajectory, drawn by one pen model.

Differences from the page_v8 compositor (legacy/compose_v8.py):
  * Chinese strokes come from SDT trajectories, letters / digits / operators from real
    MathWriting trajectories, punctuation and table rules are generated as strokes;
    nothing is a font and nothing is a pre-rendered bitmap.
  * Glyphs are placed as point sets and then drawn with the same pen: one absolute
    stroke width for the page, pressure taper at stroke ends, slight width noise. Stroke
    width therefore no longer scales with glyph size.
  * Advance follows each glyph's own ink width instead of fixed per-class steps.

  <python with numpy, opencv, pillow> -m p1.page --out runs/p1/a32_v1.png
"""
import argparse
import json
import math
import os
import pickle
import random

import cv2
import numpy as np
from PIL import Image, ImageFilter

from .content_a32 import BLOCKS

DPI = 300
W, H = int(8.268 * DPI), int(11.693 * DPI)   # A4
EM = 62                                       # Chinese character body in px
SS = 2                                        # supersampling for the ink layer
INK = (38, 42, 60)
PAPER = (252, 251, 247)

LABEL = {"{": "\\{", "}": "\\}", "\\": "\\backslash", "×": "\\times", "%": "\\%", "·": "\\cdot"}

# Vertical extent of each glyph class, in em, y down, baseline at 0.
METRIC = {"cap": (-0.66, 0.0), "x": (-0.40, 0.0), "asc_dot": (-0.62, 0.0), "desc": (-0.40, 0.22),
          "desc_dot": (-0.62, 0.22), "eq": (-0.40, -0.17), "plus": (-0.50, -0.07),
          "paren": (-0.76, 0.14), "comma": (-0.06, 0.15), "dot": (-0.07, 0.0), "colon": (-0.42, 0.0),
          "cjk": (-0.92, 0.10), "period": (-0.24, 0.02), "asc": (-0.68, 0.0),
          "apos": (-0.70, -0.46)}


def glyph_class(ch):
    if "一" <= ch <= "鿿":
        return "cjk"
    if ch.isdigit() or ch.isupper() or ch == "\\":
        return "cap"
    if ch in "bdfhklt":
        return "asc"
    if ch in "gqy":
        return "desc"
    return {"i": "asc_dot", "j": "desc_dot", "p": "desc", "=": "eq", "+": "plus", "(": "paren",
            ")": "paren", "{": "paren", "}": "paren", ",": "comma", ".": "dot", ":": "colon",
            "，": "comma", "：": "colon", "。": "period", "、": "comma", "-": "eq", "/": "paren",
            "×": "plus", "%": "cap", "'": "apos", "\u2019": "apos", "\u2018": "apos", '"': "apos",
            "\u201c": "apos", "\u201d": "apos"}.get(ch, "x")


# ---------------------------------------------------------------- glyph sources

def chaikin(p, n=2):
    for _ in range(n):
        if len(p) < 3:
            return p
        q = 0.75 * p[:-1] + 0.25 * p[1:]
        r = 0.25 * p[:-1] + 0.75 * p[1:]
        p = np.concatenate([p[:1], np.stack([q, r], 1).reshape(-1, 2), p[-1:]])
    return p


def cjk_punct(ch, rng):
    """Short generated strokes for the two full-width marks used on the page."""
    if ch == "、":
        t = np.linspace(0, 1, 6)
        return [np.stack([0.1 + 0.5 * t, 0.2 + 0.7 * t + 0.05 * np.sin(t * 3)], 1) + rng.normal(0, 0.01, (6, 2))]
    if ch == "。":
        t = np.linspace(0, 2 * np.pi * 1.05, 14) + rng.uniform(0, 6.28)
        r = rng.uniform(0.85, 1.0)
        return [np.stack([r * np.cos(t), np.sin(t)], 1) + rng.normal(0, 0.03, (14, 2))]
    if ch == "，":
        t = np.linspace(0, 1, 8)
        return [np.stack([0.3 + 0.25 * t + 0.05 * np.sin(t * 3), t * 1.0], 1) + rng.normal(0, 0.01, (8, 2))]
    dot = lambda y: np.array([[0.0, y], [0.05, y + 0.06], [0.02, y + 0.1]]) + rng.normal(0, 0.01, (3, 2))
    return [dot(0.0), dot(1.0)]


class Library:
    def __init__(self, cjk_path, mw_path, rng, per_char=6):
        self.rng = rng
        self.cjk = pickle.load(open(cjk_path, "rb"))["glyphs"]
        mw = pickle.load(open(mw_path, "rb"))
        self.mw = {}
        if all(isinstance(v[0], list) for v in mw.values()):   # already selected by p1.select_symbols
            self.mw = {k: v[:per_char] for k, v in mw.items()}
            return
        for label, items in mw.items():
            # keep the samples with the most typical aspect ratio for this symbol
            def aspect(it):
                p = np.concatenate(it["strokes"])
                w, h = p.max(0) - p.min(0)
                return math.log((w + 1e-3) / (h + 1e-3))
            a = np.array([aspect(it) for it in items])
            order = np.argsort(np.abs(a - np.median(a)))
            self.mw[label] = [items[i]["strokes"] for i in order[:per_char]]

    def sample(self, ch):
        if ch in "，：。、":
            return cjk_punct(ch, self.rng)
        pool = self.cjk[ch] if ch in self.cjk else self.mw.get(LABEL.get(ch, ch))
        if not pool:
            raise KeyError(f"no trajectory for {ch!r}")
        return [s.astype(np.float64) for s in pool[self.rng.integers(len(pool))]]


# ---------------------------------------------------------------- pen

class Pen:
    """One pen for the whole page: width in px at 300 dpi, pressure taper, width noise.

    kind (P9), as the pens of iPad notes apps and real ones:
      gel        签字笔 / 中性笔: even width, a gentle taper (the default, as before P9)
      ballpoint  圆珠笔: thinner, little taper, the ink thins and skips a little along a stroke
      fountain   钢笔: the width follows the stroke direction (a nib held at ~40 degrees)
      pencil     铅笔: a little wider, lighter; its graphite grain is added by the look
    Every stroke is also logged (centre line, width and darkness per point) so a page can be
    written as a vector PDF (p9.pdf) with the same ink."""

    KINDS = ("gel", "ballpoint", "fountain", "pencil")

    def __init__(self, width=4.0, seed=0, size=(W, H), kind="gel"):
        self.width = width
        self.kind = kind
        self.rng = np.random.default_rng(seed)
        self.size = size
        self.ink = np.zeros((size[1] * SS, size[0] * SS), np.uint8)
        self.log = []

    def _profile(self, p, u, L):
        """width (px) and darkness (0..1) per resampled point"""
        k = np.cumsum(self.rng.normal(0, 1, 4))
        noise = 1 + 0.07 * np.interp(u, np.linspace(0, 1, 4), k / (np.abs(k).max() + 1e-6))
        if self.kind == "ballpoint":
            ramp_in = 0.85 + 0.15 * np.clip(u / 0.08, 0, 1) ** 0.6
            ramp_out = 1 - 0.18 * np.clip((u - 0.85) / 0.15, 0, 1) ** 1.5
            w = 0.78 * self.width * ramp_in * ramp_out * (1 + 0.5 * (noise - 1))
            # ink flow: slow wander, now and then a thin spot (the ball skipping)
            n = max(4, int(L / 25))
            flow = np.interp(u, np.linspace(0, 1, n), self.rng.uniform(0.72, 1.0, n))
            if self.rng.random() < 0.18 and L > 30:
                c, r = self.rng.uniform(0.15, 0.85), self.rng.uniform(0.02, 0.06)
                flow = flow * (1 - 0.55 * np.exp(-((u - c) / r) ** 2))
            return w, flow
        ramp_in = 0.72 + 0.28 * np.clip(u / 0.10, 0, 1) ** 0.6
        ramp_out = 1 - 0.38 * np.clip((u - 0.82) / 0.18, 0, 1) ** 1.5
        w = self.width * ramp_in * ramp_out * noise
        if self.kind == "fountain":
            d = np.gradient(p, axis=0)
            th = np.arctan2(d[:, 1], d[:, 0])
            th = np.convolve(np.unwrap(th), np.ones(5) / 5, mode="same") if len(th) > 5 else th
            w = w * (0.45 + 0.95 * np.abs(np.sin(th - np.deg2rad(-40))))
            return w, np.ones_like(u)
        if self.kind == "pencil":
            return 1.15 * w, np.full_like(u, 0.78)
        return w, np.ones_like(u)

    def stroke(self, pts, width_k=1.0, dark=1.0):
        pts = chaikin(np.asarray(pts, np.float64), 2)
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        L = seg.sum()
        if len(pts) < 2 or L < 0.5:
            c = pts.mean(0) * SS
            r = self.width * width_k * 0.55 * SS
            v = dark * (0.78 if self.kind == "pencil" else 1.0)
            cv2.circle(self.ink, (int(c[0] * 16), int(c[1] * 16)), int(r * 16), int(255 * v), -1, cv2.LINE_AA, 4)
            self.log.append((pts.mean(0)[None], np.array([2 * r / SS]), np.array([v])))
            return
        s = np.concatenate([[0], np.cumsum(seg)])
        n = max(2, int(L / 0.6))
        t = np.linspace(0, L, n)
        p = np.stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])], 1)
        u = t / L
        wp, flow = self._profile(p, u, L)
        w = wp * width_k * self.rng.uniform(0.93, 1.05)
        vv = 255 * dark * flow
        for (x, y), wi, v in zip(p * SS, w * SS, vv):
            cv2.circle(self.ink, (int(x * 16), int(y * 16)), max(1, int(wi * 8)), int(v), -1, cv2.LINE_AA, 4)
        keep = np.unique(np.r_[np.arange(0, n, 4), n - 1])
        self.log.append((p[keep], w[keep], (dark * flow)[keep]))

    def alpha(self):
        return cv2.resize(self.ink, self.size, interpolation=cv2.INTER_AREA)


# ---------------------------------------------------------------- page

class Page:
    def __init__(self, lib, pen, seed, slant=None):
        self.lib, self.pen = lib, pen
        self.rng = random.Random(seed)
        self.x0 = int(0.105 * W)
        self.y = int(0.072 * H)
        self.slant = self.rng.uniform(0.06, 0.10) if slant is None else slant   # one slant for every glyph
        self.boxes = []

    def place(self, ch, x, baseline, em):
        """Fit the glyph's ink into its class box, jitter it, draw it; return its ink width."""
        strokes = self.lib.sample(ch)
        cls = glyph_class(ch)
        top, bot = METRIC[cls]
        p = np.concatenate(strokes)
        lo, hi = p.min(0), p.max(0)
        w, h = max(hi[0] - lo[0], 1e-6), max(hi[1] - lo[1], 1e-6)
        box_h = (bot - top) * em
        if cls == "cjk":
            k = 1.04 * em / max(w, h) * self.rng.uniform(0.94, 1.04)
        else:
            k = box_h / h * self.rng.uniform(0.93, 1.06)
            k = min(k, (1.0 if cls != "eq" else 0.62) * em / w)
        th = math.radians(self.rng.uniform(-2.0, 2.0))
        sh = self.slant + self.rng.uniform(-0.04, 0.04)
        cy_box = baseline + (top + bot) / 2 * em + self.rng.uniform(-0.02, 0.02) * em
        out, xs, ys = [], [], []
        for s in strokes:
            q = (s - (lo + hi) / 2) * k
            q = q @ np.array([[math.cos(th), math.sin(th)], [-math.sin(th), math.cos(th)]])
            q[:, 0] -= sh * q[:, 1]
            out.append(q)
        allq = np.concatenate(out)
        left = allq[:, 0].min()
        for q in out:
            q[:, 0] += x - left
            q[:, 1] += cy_box
            xs.append(q[:, 0]); ys.append(q[:, 1])
        dark = self.rng.uniform(0.88, 1.0)
        for q in out:
            self.pen.stroke(q, dark=dark)
        xs, ys = np.concatenate(xs), np.concatenate(ys)
        self.boxes.append({"ch": ch, "box": [int(xs.min()) - 3, int(ys.min()) - 3, int(xs.max()) + 4, int(ys.max()) + 4]})
        return xs.max() - xs.min()

    def write(self, text, x, baseline, em, drift=True):
        start, prev = x, ""
        amp = self.rng.uniform(0.010, 0.025) * em if drift else 0
        phase = self.rng.uniform(0, 6.28)
        rise = math.tan(math.radians(self.rng.uniform(-0.5, 0.3)))
        for ch in text:
            if ch == " ":
                x += em * self.rng.uniform(0.28, 0.36)
                prev = ch
                continue
            if ch in "=+" or prev in "=+":
                x += em * 0.07
            if ch in "，" and prev:
                x -= em * 0.05
            b = baseline + amp * math.sin(phase + (x - start) / em * 0.55) + (x - start) * rise
            wd = self.place(ch, x, b, em)
            gap = 0.16 if glyph_class(ch) == "cjk" else 0.11
            if ch in "，：":
                gap = 0.42
            x += wd + em * gap * self.rng.uniform(0.8, 1.25)
            prev = ch
        return x - start

    def measure(self, text, em):
        """Rough width for centring table cells; real widths vary by a few percent."""
        t = 0.0
        for ch in text:
            t += em * (0.32 if ch == " " else 0.55 if glyph_class(ch) in ("cap", "x", "desc") else
                       0.22 if ch in ".," else 1.06 if glyph_class(ch) == "cjk" else 0.5)
        return t

    def line(self, text, indent):
        self.write(text, self.x0 + indent * EM + self.rng.uniform(-0.03, 0.03) * EM, self.y + EM * 0.80, EM)
        self.y += EM * self.rng.uniform(1.34, 1.42)

    def rule(self, p1, p2):
        (x1, y1), (x2, y2) = p1, p2
        L = math.hypot(x2 - x1, y2 - y1)
        n = max(8, int(L / 6))
        t = np.linspace(-self.rng.uniform(0.005, 0.02), 1 + self.rng.uniform(0.005, 0.02), n)
        ux, uy = (x2 - x1) / L, (y2 - y1) / L
        bend = self.rng.uniform(-2.5, 2.5) * np.sin(np.pi * t) + np.cumsum(np.random.default_rng(self.rng.randrange(1 << 30)).normal(0, 0.25, n))
        pts = np.stack([x1 + ux * L * t - uy * bend, y1 + uy * L * t + ux * bend], 1)
        self.pen.stroke(pts, width_k=0.92)

    def table(self, rows, col_w, xoff):
        x0 = self.x0 + xoff * EM
        xs = [x0]
        for cw in col_w:
            xs.append(xs[-1] + cw * EM)
        rh = [EM * (1.70 if i == 0 and len(rows) > 2 else 1.60) for i in range(len(rows))]
        ys = [self.y]
        for h in rh:
            ys.append(ys[-1] + h)
        cem = EM * 0.92
        for i, row in enumerate(rows):
            for j, cell in enumerate(row):
                cx = (xs[j] + xs[j + 1]) / 2 - self.measure(cell, cem) / 2
                self.write(cell, cx, (ys[i] + ys[i + 1]) / 2 + cem * 0.32, cem, drift=False)
        for y in (ys[0], ys[1], ys[-1]):
            self.rule((xs[0], y), (xs[-1], y))
        self.rule((xs[1], ys[0]), (xs[1], ys[-1]))
        self.y = ys[-1] + EM * 0.9

    def build(self):
        for b in BLOCKS:
            if b[0] == "line":
                self.line(b[1], b[2])
            elif b[0] == "table":
                self.table(b[1], b[2], b[3])
            else:
                self.y += EM * b[1]

    def render(self, path, seed):
        alpha = Image.fromarray(self.pen.alpha()).filter(ImageFilter.GaussianBlur(0.4))
        nprng = np.random.default_rng(seed)
        yy, xx = np.mgrid[0:H, 0:W]
        light = (1.0 + 0.026 * np.cos((xx / W - 0.34) * 2.1) + 0.020 * np.cos((yy / H - 0.28) * 1.9)
                 - 0.045 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2))
        spec = getattr(self, "paper", None) or {}
        base_col = spec.get("color", PAPER)
        paper = np.clip(np.array(base_col, np.float32)[None, None] * light[..., None]
                        + nprng.normal(0, 2.3, (H, W))[..., None], 0, 255).astype(np.uint8)
        if spec:
            paper = draw_paper(paper, spec, light)
        page = Image.composite(Image.new("RGB", (W, H), INK), Image.fromarray(paper), alpha)
        m = 18
        page = page.crop((m, m, W - m, H - m))
        g = nprng.normal(0, 1.6, (page.height, page.width, 1))
        page = Image.fromarray(np.clip(np.asarray(page, np.float32) + g, 0, 255).astype(np.uint8))
        page.save(path, optimize=True)
        boxes = [{"ch": b["ch"], "box": [v - m for v in b["box"]]} for b in self.boxes]
        with open(path + ".boxes.json", "w") as f:
            json.dump(boxes, f, ensure_ascii=False)
        print(f"wrote {path}  {page.width}x{page.height}  glyphs {len(boxes)}  bottom y {int(self.y)}/{H}")


PAPERS = {
    # the user's homework template (iPad notes app): cream paper, grey rulings 6.72 mm apart,
    # two ruled columns
    "ruled_cream": {"color": (253, 252, 232), "rule_color": (208, 210, 211), "rule_w": 3,
                    "spacing_mm": 6.72, "first_mm": 17.24, "columns_mm": [(7.06, 99.84), (110.8, 203.2)]},
    # a school exercise book: white, blue rulings, a red margin line
    "ruled_blue": {"color": (250, 250, 246), "rule_color": (150, 182, 222), "rule_w": 3,
                   "spacing_mm": 8.0, "first_mm": 26.0, "columns_mm": [(0.0, 210.0)],
                   "margin_mm": 24.0, "margin_color": (226, 120, 120)},
    # squared paper, 5 mm
    "grid": {"color": (251, 251, 248), "rule_color": (176, 206, 196), "rule_w": 2,
             "spacing_mm": 5.0, "first_mm": 10.0, "columns_mm": [(10.0, 200.0)], "grid": True, "line_every": 2},
}


from p9.papers import PAPERS9  # noqa: E402  (P9 template library)

PAPERS.update(PAPERS9)


def paper_rules(spec):
    """Ruling y positions in page px."""
    from p9.papers import rules_mm
    mm = DPI / 25.4
    return [y * mm for y in rules_mm(spec)]


def draw_paper(paper, spec, light):
    from p9.papers import raster
    if spec.get("invisible") and not spec.get("decor"):
        return paper
    return raster(paper, spec, DPI, light)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--cjk", default="data/p1/cjk_307.pkl")
    ap.add_argument("--mw", default="data/p1/mw_symbols.pkl")
    ap.add_argument("--pen", type=float, default=4.0, help="stroke width in px at 300 dpi")
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--slant", type=float, default=None,
                    help="extra shear for every glyph; 0 keeps each writer's own slant")
    args = ap.parse_args()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    lib = Library(args.cjk, args.mw, np.random.default_rng(args.seed))
    page = Page(lib, Pen(args.pen, args.seed), args.seed, args.slant)
    page.build()
    page.render(args.out, args.seed)


if __name__ == "__main__":
    main()
