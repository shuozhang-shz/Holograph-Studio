"""P9: a written document as a vector PDF, the way GoodNotes / Notability export a page: the
template is printed as vector lines and text, every pen stroke is one filled outline (its width
changing along the stroke), pasted pictures are embedded images.

  write(pages, path, ink=(18, 18, 20))
    pages: [{"spec": paper spec, "log": Pen.log, "images": [(file, (x0, y0, x1, y1) px)], "kind": pen kind}]

Page px are at 300 dpi (p1.page.DPI) on A4; PDF units are points (72 per inch).
"""
import numpy as np

PX = 72.0 / 300.0            # page px -> pt
MM = 72.0 / 25.4             # mm -> pt
A4 = (595.276, 841.89)


def outline(p, w, cap_n=6):
    """closed polygon around a centre line p (N, 2) with full width w (N,): both sides and round caps"""
    if len(p) == 1:
        r = w[0] / 2
        a = np.linspace(0, 2 * np.pi, 12, endpoint=False)
        return p[0] + r * np.stack([np.cos(a), np.sin(a)], 1)
    d = np.gradient(p, axis=0)
    n = np.stack([-d[:, 1], d[:, 0]], 1)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    r = (w / 2)[:, None]
    left, right = p + n * r, p - n * r

    def cap(c, rr, nv, sign):
        a0 = np.arctan2(nv[1], nv[0])
        a = a0 + sign * np.linspace(0, np.pi, cap_n + 2)[1:-1]
        return c + rr * np.stack([np.cos(a), np.sin(a)], 1)

    end = cap(p[-1], r[-1, 0], n[-1], -1)          # from left[-1] round to right[-1]
    start = cap(p[0], r[0, 0], -n[0], -1)          # from right[0] round to left[0]
    return np.concatenate([left, end, right[::-1], start])


def _simplify(p, w, v, tol=0.35):
    """drop points that a straight line between neighbours already gives (px)"""
    if len(p) <= 3:
        return p, w, v
    keep = [0]
    for i in range(1, len(p) - 1):
        a, b, c = p[keep[-1]], p[i], p[i + 1]
        ab, ac = b - a, c - a
        L = np.linalg.norm(ac)
        dist = abs(ab[0] * ac[1] - ab[1] * ac[0]) / (L + 1e-9)
        if dist > tol or abs(w[i] - w[keep[-1]]) > 0.15 * w[keep[-1]] or i - keep[-1] > 12:
            keep.append(i)
    keep.append(len(p) - 1)
    return p[keep], w[keep], v[keep]


def _c(rgb):
    return tuple(float(v) / 255.0 for v in rgb)


def _paper(page, spec, fitz):
    from p9.papers import elements
    page.draw_rect(page.rect, color=None, fill=_c(spec.get("color", (252, 252, 250)) if spec else (252, 252, 250)),
                   width=0)
    sh = page.new_shape()
    texts = []
    for e in elements(spec or {}):
        c = _c(e["c"])
        if e["t"] == "line":
            x0, y0, x1, y1 = (v * MM for v in e["p"])
            sh.draw_line((x0, y0), (x1, y1))
            sh.finish(color=c, width=float(e["w"]) * MM, lineCap=0)
        elif e["t"] == "rect":
            x0, y0, x1, y1 = (v * MM for v in e["p"])
            sh.draw_rect(fitz.Rect(x0, y0, x1, y1))
            f = e.get("fill")
            sh.finish(color=c, fill=_c(f) if f is not None else None, width=e["w"] * MM)
        elif e["t"] == "circle":
            x, y = (v * MM for v in e["p"])
            sh.draw_circle((x, y), e["r"] * MM)
            f = e.get("fill")
            sh.finish(color=None if f is not None else c, fill=_c(f) if f is not None else None,
                      width=e.get("w", 0) * MM)
        elif e["t"] == "text":
            texts.append((e, c))
    sh.commit()
    for e, c in texts:
        x, y = (v * MM for v in e["p"])
        page.insert_text((x, y), e["s"], fontname="china-s", fontsize=e["size"] * MM / 0.72, color=c)


def write(pages, path, ink=(18, 18, 20)):
    import fitz
    doc = fitz.open()
    for pg in pages:
        page = doc.new_page(width=A4[0], height=A4[1])
        _paper(page, pg.get("spec"), fitz)
        for f, (x0, y0, x1, y1) in pg.get("images", []):
            page.insert_image(fitz.Rect(x0 * PX, y0 * PX, x1 * PX, y1 * PX), filename=f, keep_proportion=True)
        kind = pg.get("kind", "gel")
        col = _c(pg.get("ink", ink))
        sh = page.new_shape()
        # strokes of one darkness are filled together (one opacity per stroke, as notes apps do)
        for p, w, v in pg["log"]:
            p, w, v = _simplify(np.asarray(p, float), np.asarray(w, float), np.asarray(v, float))
            poly = outline(p, np.maximum(w, 0.6)) * PX
            sh.draw_polyline([(float(q[0]), float(q[1])) for q in poly])
            op = float(np.clip(np.mean(v), 0.05, 1.0))
            if kind == "pencil":
                op *= 0.85
            sh.finish(color=None, fill=col, closePath=True, fill_opacity=op, even_odd=False)
        sh.commit()
    doc.save(path, garbage=3, deflate=True)
    doc.close()
    return path
