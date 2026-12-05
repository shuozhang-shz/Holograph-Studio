"""Read a paper glyph sheet that was filled in digitally (e.g. written on the PDF with a stylus on
an iPad and exported): the ink is kept as vector paths, one filled outline per stroke, in writing
order. Much better than a photo: strokes keep their order and exact shape.

Each stroke outline is rasterised on its own (25 px/mm), thinned to its centre line and traced;
strokes are assigned to the sheet's boxes and lines (p3.paper.layout) by where their ink lies,
and written in the online sheet's export format for p3.ingest. Pure python + numpy + PIL.

  python3 -m p3.paper_pdf --pdf data/p3/me/sheet_filled.pdf --name me    # -> data/p3/export/me/p3/*.json
"""
import argparse
import json
import os
import re
import zlib

import numpy as np
from PIL import Image, ImageDraw

from p3.paper import PAGE_H, PAGE_W, layout, merge_through_junctions, smooth, thin, trace

RES = 25.0      # px per mm for the per-stroke raster


def pdf_objects(b):
    return {int(m.group(1)): m.group(2) for m in re.finditer(rb"(\d+) 0 obj(.*?)endobj", b, re.S)}


def stream(body):
    raw = body.split(b"stream", 1)[1].rsplit(b"endstream", 1)[0]
    raw = raw[2:] if raw[:2] == b"\r\n" else raw[1:] if raw[:1] in b"\r\n" else raw
    return zlib.decompressobj().decompress(raw)


def page_info(objs):
    for n, body in objs.items():
        if re.search(rb"/Type\s*/Page\b", body):
            mb = [float(v) for v in re.search(rb"/MediaBox\s*\[([^\]]*)\]", body).group(1).split()]
            return n, mb
    raise RuntimeError("no page")


def ink_paths(b):
    """Filled paths of the drawing form objects -> [list of polygons (N, 2) in PDF points, y up],
    one entry per fill, in drawing order."""
    objs = pdf_objects(b)
    out = []
    for n, body in sorted(objs.items()):
        head = body.split(b"stream")[0]
        if b"/Subtype /Form" not in head or b"stream" not in body:
            continue
        data = stream(body)
        if data.count(b" m") < 20:            # not an ink layer
            continue
        if re.search(rb"/Matrix\s*\[([^\]]*)\]", head):
            M = [float(v) for v in re.search(rb"/Matrix\s*\[([^\]]*)\]", head).group(1).split()]
        else:
            M = [1, 0, 0, 1, 0, 0]
        toks = re.findall(rb"-?\d*\.?\d+(?:[eE][-+]?\d+)?|[A-Za-z*']+|/[^\s/\[\]()<>]+", data)
        nums, subs, cur, polys = [], [], [], []
        for t in toks:
            if re.fullmatch(rb"-?\d*\.?\d+(?:[eE][-+]?\d+)?", t):
                nums.append(float(t))
                continue
            op = t.decode("latin-1")
            if op == "m":
                if len(cur) > 1:
                    subs.append(np.array(cur))
                cur = [nums[-2:]]
            elif op == "l":
                cur.append(nums[-2:])
            elif op in ("c", "v", "y"):
                p0 = np.array(cur[-1]) if cur else np.zeros(2)
                if op == "c":
                    p1, p2, p3 = np.array(nums[-6:-4]), np.array(nums[-4:-2]), np.array(nums[-2:])
                elif op == "v":
                    p1, p2, p3 = p0, np.array(nums[-4:-2]), np.array(nums[-2:])
                else:
                    p1, p2, p3 = np.array(nums[-4:-2]), np.array(nums[-2:]), np.array(nums[-2:])
                for s in np.linspace(0.25, 1.0, 4):
                    q = (1 - s) ** 3 * p0 + 3 * (1 - s) ** 2 * s * p1 + 3 * (1 - s) * s ** 2 * p2 + s ** 3 * p3
                    cur.append(list(q))
            elif op == "h":
                if len(cur) > 1:
                    subs.append(np.array(cur))
                cur = []
            elif op in ("f", "f*", "F", "B", "B*", "b", "b*"):
                if len(cur) > 1:
                    subs.append(np.array(cur))
                cur = []
                if subs:
                    polys.append([s @ np.array([[M[0], M[1]], [M[2], M[3]]]) + [M[4], M[5]] for s in subs])
                subs = []
            elif op in ("n", "S", "s", "re", "W", "W*"):
                if op in ("n", "S", "s"):
                    subs, cur = [], []
            nums = [] if op not in ("re",) else []
        out += polys
    return out


def to_mm(poly, mb):
    x0, y0, x1, y1 = mb
    sx, sy = PAGE_W / (x1 - x0), PAGE_H / (y1 - y0)
    return np.stack([(poly[:, 0] - x0) * sx, (y1 - poly[:, 1]) * sy], 1)


def centre_line(subs_mm, spur_mm=0.6, gap_mm=0.3):
    """Filled outline (one or more rings, mm) -> centre-line pieces (mm) for the stroke.
    The outline is rasterised, lightly smoothed and thinned; skeleton pieces shorter than spur_mm
    (boundary spurs of thinning) are dropped, and the rest are chained nearest-first from the
    outline's start (PencilKit outlines start at the pen-down end) into one polyline."""
    from PIL import ImageFilter
    P = np.concatenate(subs_mm)
    lo = P.min(0) - 0.4
    hi = P.max(0) + 0.4
    w, h = int((hi[0] - lo[0]) * RES) + 1, int((hi[1] - lo[1]) * RES) + 1
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    for s in subs_mm:
        q = [tuple(v) for v in (s - lo) * RES]
        if len(q) >= 3:
            d.polygon(q, fill=255)
    im = im.filter(ImageFilter.GaussianBlur(2.0))
    m = np.asarray(im) > 110
    if m.sum() == 0:
        return None
    sk = thin(m)
    pieces = trace(sk, min_len=1) if sk.sum() > 1 else []
    pieces = [p / RES + lo for p in pieces if len(p)]
    if not pieces:
        c = np.argwhere(m).mean(0)[::-1] / RES + lo
        return [c[None]]
    plen = [float(np.hypot(*np.diff(p, axis=0).T).sum()) if len(p) > 1 else 0.0 for p in pieces]
    longest = max(plen)
    keep = [p for p, L in zip(pieces, plen) if L >= spur_mm or L >= 0.8 * longest]
    start = subs_mm[0][0]
    chain, left, pos = [], list(range(len(keep))), start
    while left:
        best = min(left, key=lambda i: min(np.hypot(*(keep[i][0] - pos)), np.hypot(*(keep[i][-1] - pos))))
        p = keep[best]
        if np.hypot(*(p[-1] - pos)) < np.hypot(*(p[0] - pos)):
            p = p[::-1]
        chain.append(p)
        pos = p[-1]
        left.remove(best)
    # join pieces only where they touch; a larger gap would draw a line that is not in the ink
    # (re-traced junctions, e.g. the middle of a "3"), so the stroke is split there instead
    out = [chain[0]]
    for p in chain[1:]:
        if np.hypot(*(p[0] - out[-1][-1])) <= gap_mm:
            out[-1] = np.concatenate([out[-1], p])
        else:
            out.append(p)
    return out


def _resample_closed(P, n):
    Q = np.vstack([P, P[:1]])
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(Q, axis=0).T))]
    t = np.linspace(0, d[-1], n, endpoint=False)
    return np.stack([np.interp(t, d, Q[:, 0]), np.interp(t, d, Q[:, 1])], 1), d[-1]


def _resample_open(P, m):
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    if d[-1] <= 0:
        return np.repeat(P[:1], m, 0)
    t = np.linspace(0, d[-1], m)
    return np.stack([np.interp(t, d, P[:, 0]), np.interp(t, d, P[:, 1])], 1)


def centre_line_pairs(subs_mm, n=240, m=80):
    """Centre line of a filled stroke outline without thinning. A PencilKit stroke outline runs
    along one side of the stroke, round the far tip and back along the other side. Choose the two
    tips (a, b) so that the two sides, matched by arc-length fraction, are as close and as evenly
    spaced as possible; the centre line is the midpoint of matched points, tip to tip, so nothing
    is cut off at junctions or ends. The end nearer the outline's first point is taken as pen-down."""
    ring = max(subs_mm, key=len)
    if len(ring) < 4:
        return [ring.mean(0)[None]]
    R, perim = _resample_closed(ring, n)
    if perim < 0.6:                       # a dot
        return [R.mean(0)[None]]
    best, best_ab = np.inf, (0, n // 2)
    for a in range(0, n, 3):
        for k in range(int(0.3 * n), int(0.7 * n) + 1, 3):
            b = (a + k) % n
            idx1 = (a + np.arange(k + 1)) % n                 # a -> b
            idx2 = (b + np.arange(n - k + 1)) % n             # b -> a
            s1 = _resample_open(R[idx1], 24)
            s2 = _resample_open(R[idx2], 24)[::-1]
            dist = np.hypot(*(s1 - s2).T)
            cost = dist[3:-3].mean() + 0.5 * dist[3:-3].std()
            if cost < best:
                best, best_ab = cost, (a, k)
    a, k = best_ab
    b = (a + k) % n
    s1 = _resample_open(R[(a + np.arange(k + 1)) % n], m)
    s2 = _resample_open(R[(b + np.arange(n - k + 1)) % n], m)[::-1]
    c = (s1 + s2) / 2
    if np.hypot(*(c[-1] - ring[0])) < np.hypot(*(c[0] - ring[0])):
        c = c[::-1]
    return [c]


def assign(strokes_mm, cells):
    """Stroke -> cell index by the share of its points inside the cell (lines get 2 mm of slack)."""
    out = []
    for s in strokes_mm:
        P = np.concatenate(s)
        best, bi = 0.0, None
        for i, c in enumerate(cells):
            sl = 2.5 if c["kind"] == "line" else 0.3
            inside = ((P[:, 0] >= c["x"] - sl) & (P[:, 0] <= c["x"] + c["w"] + sl) &
                      (P[:, 1] >= c["y"] - sl) & (P[:, 1] <= c["y"] + c["h"] + sl)).mean()
            if inside > best:
                best, bi = inside, i
        out.append(bi if best >= 0.5 else None)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--name", default="me")
    ap.add_argument("--out", default="data/p3/export")
    args = ap.parse_args()
    b = open(args.pdf, "rb").read()
    _, mb = page_info(pdf_objects(b))
    polys = ink_paths(b)
    strokes = []
    for subs in polys:
        mm = [to_mm(s, mb) for s in subs]
        cl = centre_line_pairs(mm)
        if cl:
            strokes.append(cl)
    cells, _, _ = layout()
    where = assign(strokes, cells)
    docs, by_cell = {}, {}
    for s, i in zip(strokes, where):
        if i is not None:
            by_cell.setdefault(i, []).extend(s)
    for i, c in enumerate(cells):
        S = by_cell.get(i)
        if not S:
            continue
        u = c["w"] if c["kind"] == "box" else c["h"]
        st = [[[round((x - c["x"]) / u, 4), round((y - c["y"]) / u, 4), 0] for x, y in smooth(p * 10) / 10] for p in S]
        d = docs.setdefault(c["key"], {"key": c["key"], "part": c["part"], "kind": c["kind"], "text": c["text"],
                                       "latex": c["latex"], "samples": []})
        d["samples"].append({"strokes": st, "w": 0, "h": 0, "pointer": "pdf", "at": 0})
    d = os.path.join(args.out, args.name, "p3")
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    for k, doc in docs.items():
        json.dump(doc, open(os.path.join(d, k + ".json"), "w"), ensure_ascii=False)
    empty = [c["key"] + (f"#{c['sample']}" if c["sample"] else "") + " " + c["text"] for i, c in enumerate(cells) if i not in by_cell]
    n_out = sum(1 for w in where if w is None)
    print(f"{len(polys)} ink paths -> {len(strokes)} strokes; {len(strokes) - n_out} placed in {len(by_cell)} areas, "
          f"{n_out} outside every area; empty: {', '.join(empty) if empty else 'none'} -> {d}")


if __name__ == "__main__":
    main()
