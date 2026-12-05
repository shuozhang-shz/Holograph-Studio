"""P11 entry 1: handwritten PDFs exported by different note apps. The ink of a page reaches the PDF
in a few ways; each is written here into a ruled page with the same strokes (a simulated
writer's natural lines, p11.simulate), and read back by the P5 extractor (p3.homework._extract_one):

  pencilkit     one filled outline per stroke (Apple Notes / PencilKit, GoodNotes)
  fill_stroke   filled outline also stroked in the same colour (some apps)
  stroked       stroked centre lines with round caps (several Android apps, Xournal++)
  batched       one fill per line holding every stroke's outline as sub-paths
  raster        ink exported as a picture on the page (no vector ink)
  marked        pencilkit in blue ink with a translucent highlighter over some words (must be ignored)

Reported per style: strokes drawn / read, rulings found, mean and 95th-percentile distance from the
drawn centre lines to the read ones (mm), and the share of drawn ink within 0.5 mm of read ink.

  python3 -m p11.test_apps --export data/p11/export/sim_long_zh_6     # -> runs/p11/test_apps.json
"""
import argparse
import json
import os

import numpy as np

from p11.test_read import load_docs, outline

PT = 72 / 25.4
SPACING, TOP, LEFT = 8.0, 30.0, 18.0
STYLES = ["pencilkit", "fill_stroke", "stroked", "batched", "raster", "marked"]


def lines_mm(docs, n=8):
    """natural and held lines of the export, placed on the rulings (mm)"""
    out = []
    keys = sorted(k for k in docs if k.startswith(("ln-", "ho-")))[:n]
    for i, k in enumerate(keys):
        S = [np.asarray([[p[0], p[1]] for p in s], np.float64) for s in docs[k]["samples"][0]["strokes"]]
        S = [s for s in S if len(s)]
        P = np.concatenate(S)
        lo, hi = P.min(0), P.max(0)
        k_ = min(5.0 / max(hi[1] - lo[1], 1e-6), 170.0 / max(hi[0] - lo[0], 1e-6))
        base = TOP + (i + 1) * SPACING - 1.0
        out.append([(s - [lo[0], hi[1]]) * k_ + [LEFT, base] for s in S])
    return out


def page(doc, L, style, rng, pen=0.5):
    import fitz
    pg = doc.new_page(width=210 * PT, height=297 * PT)
    sh = pg.new_shape()
    for i in range(30):
        y = (TOP + i * SPACING) * PT
        sh.draw_line(fitz.Point(12 * PT, y), fitz.Point(198 * PT, y))
    sh.finish(color=(0.72, 0.8, 0.9), width=0.4)
    sh.commit()
    ink = (0.1, 0.1, 0.12) if style != "marked" else (0.1, 0.2, 0.65)
    if style == "raster":
        from PIL import Image, ImageDraw
        k = 12.0
        im = Image.new("RGBA", (int(210 * k), int(297 * k)), (255, 255, 255, 0))
        d = ImageDraw.Draw(im)
        for S in L:
            for s in S:
                d.line([tuple(q * k) for q in s], fill=(25, 25, 30, 255), width=int(pen * k), joint="curve")
        f = "/tmp/_fn_raster.png" if not os.environ.get("TMPDIR") else os.path.join(os.environ["TMPDIR"], "_fn_raster.png")
        im.save(f)
        pg.insert_image(pg.rect, filename=f)
        return
    for S in L:
        if style == "batched":
            sh = pg.new_shape()
            for s in S:
                poly = outline(s, pen) * PT
                sh.draw_polyline([fitz.Point(*q) for q in poly] + [fitz.Point(*poly[0])])
            sh.finish(color=None, fill=ink, closePath=True, even_odd=False)
            sh.commit()
            continue
        for s in S:
            sh = pg.new_shape()
            if style == "stroked":
                sh.draw_polyline([fitz.Point(*q) for q in s * PT])
                sh.finish(color=ink, width=pen * PT, lineCap=1, lineJoin=1, closePath=False)
            else:
                poly = outline(s, pen) * PT
                sh.draw_polyline([fitz.Point(*q) for q in poly] + [fitz.Point(*poly[0])])
                sh.finish(color=ink if style == "fill_stroke" else None, fill=ink, width=0.1 * PT, closePath=True)
            sh.commit()
    if style == "marked":
        for S in L[::3]:
            P = np.concatenate(S)
            sh = pg.new_shape()
            sh.draw_rect(fitz.Rect(P[:, 0].min() * PT, (P[:, 1].min() - 0.5) * PT, (P[:, 0].min() + 40) * PT, (P[:, 1].max() + 0.5) * PT))
            sh.finish(color=None, fill=(1.0, 0.92, 0.2), fill_opacity=0.35)
            sh.commit()


def compare(L, got):
    A = np.concatenate([np.concatenate(S) for S in L])
    B = np.concatenate(got) if got else np.zeros((1, 2))
    # subsample for speed
    A = A[:: max(1, len(A) // 6000)]
    B = B[:: max(1, len(B) // 6000)]
    dA = np.array([np.sqrt(((B - a) ** 2).sum(1)).min() for a in A])
    dB = np.array([np.sqrt(((A - b) ** 2).sum(1)).min() for b in B])
    return {"dist_mean_mm": float(0.5 * (dA.mean() + dB.mean())), "dist_p95_mm": float(np.percentile(np.r_[dA, dB], 95)),
            "covered_0.5mm": float((dA < 0.5).mean()), "spurious_0.5mm": float((dB >= 0.5).mean())}


def main():
    import fitz
    from p3.homework import _extract_one
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", required=True)
    ap.add_argument("--styles", nargs="+", default=STYLES)
    a = ap.parse_args()
    _, docs = load_docs(a.export)
    L = lines_mm(docs)
    rng = np.random.default_rng(0)
    os.makedirs("runs/p11/test_apps", exist_ok=True)
    res = {}
    for st in a.styles:
        f = f"runs/p11/test_apps/{st}.pdf"
        doc = fitz.open()
        page(doc, L, st, rng)
        doc.save(f)
        r = _extract_one((f, 0))
        res[st] = {"strokes_drawn": sum(len(S) for S in L), "strokes_read": len(r["strokes"]), "rulings": len(r["rules"]),
                   **compare(L, r["strokes"])}
        print(st, {k: round(v, 3) if isinstance(v, float) else v for k, v in res[st].items()}, flush=True)
    json.dump(res, open("runs/p11/test_apps.json", "w"), indent=1)


if __name__ == "__main__":
    main()
