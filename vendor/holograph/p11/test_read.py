"""P11: test the sheet readers end to end on simulated fillings (p11.simulate).

The export's strokes are written into the blank sheet PDF as tablet ink, the way note apps
export it: half the strokes as filled outlines (GoodNotes, Notability, PencilKit), half as stroked
paths (some Android apps), with the pages shuffled and an extra blank page added (the page code
finds them). Then
  pdf    p11.read.read_pdf on the filled PDF
  photo  each page rendered at 150 dpi, photographed badly (rotation, perspective, uneven light,
         blur, noise, JPEG), p11.read.read_photo
Both readings are compared with what was drawn: items found, strokes per item, and the mean
distance from the drawn centre line to the read one (box units; 1 = the box side).

  python3 -m p11.test_read --export data/p11/export/sim_long_zh_6
"""
import argparse
import glob
import json
import os

import numpy as np

from p11.paper import OUT as SHEET_DIR, PDF_NAME, layout
from p11.read import read_pdf, read_photo, save

PEN_MM = 0.45


def load_docs(folder):
    meta = json.load(open(os.path.join(folder, "meta.json")))
    docs = {}
    for f in glob.glob(os.path.join(folder, "*.json")):
        d = json.load(open(f))
        if d.get("key"):
            docs[d["key"]] = d
    return meta["sheet"], docs


def placed(sheet, docs, rng):
    """-> {page: [(cell, [stroke (N,2) mm])]}: each sample fitted into its writing area"""
    out = {}
    for pno, pg in enumerate(layout(sheet)):
        for c in pg["cells"]:
            d = docs.get(c["key"])
            if not d or len(d["samples"]) <= c["sample"]:
                continue
            S = [np.asarray([[p[0], p[1]] for p in s], np.float64) for s in d["samples"][c["sample"]]["strokes"]]
            S = [s for s in S if len(s)]
            if not S:
                continue
            P = np.concatenate(S)
            lo, hi = P.min(0), P.max(0)
            if c["kind"] == "box":
                k = rng.uniform(0.55, 0.72) * c["w"] / max((hi - lo).max(), 1e-6)
                off = np.array([c["x"] + c["w"] / 2, c["y"] + c["h"] / 2]) - (lo + hi) / 2 * k + rng.uniform(-0.5, 0.5, 2)
            else:
                k = 7.5 / max(hi[1] - lo[1], 1e-6)
                k = min(k, (c["w"] - 4) / max(hi[0] - lo[0], 1e-6))
                off = np.array([c["x"] + 2.0, c["y"] + c["h"] * 0.78]) - np.array([lo[0], hi[1] - 0.12 * (hi[1] - lo[1])]) * k
            out.setdefault(pno, []).append((c, [s * k + off for s in S]))
    return out


def outline(s, w):
    """polyline (mm) -> closed outline polygon of a pen of width w, starting at the pen-down end"""
    if len(s) < 2:
        t = np.linspace(0, 2 * np.pi, 12, endpoint=False)
        return s[0] + w / 2 * np.stack([np.cos(t), np.sin(t)], 1)
    d = np.gradient(s, axis=0)
    n = np.stack([-d[:, 1], d[:, 0]], 1)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    a, b = s + n * w / 2, s - n * w / 2
    t = np.linspace(-np.pi / 2, np.pi / 2, 6)[1:-1]
    v = s[-1] - s[-2]
    ang = np.arctan2(v[1], v[0])
    cap = s[-1] + w / 2 * np.stack([np.cos(ang - t), np.sin(ang - t)], 1)
    return np.vstack([a, cap, b[::-1]])


def write_pdf(sheet, P, path, rng):
    import fitz
    blank = fitz.open(os.path.join(SHEET_DIR, PDF_NAME[sheet]))
    out = fitz.open()
    order = list(rng.permutation(len(blank)))
    k = 72 / 25.4
    for pno in order:
        out.insert_pdf(blank, from_page=int(pno), to_page=int(pno))
        page = out[-1]
        i = 0
        for c, S in P.get(int(pno), []):
            for s in S:
                sh = page.new_shape()
                if i % 2 == 0:
                    poly = outline(s, PEN_MM) * k
                    sh.draw_polyline([fitz.Point(*q) for q in poly] + [fitz.Point(*poly[0])])
                    sh.finish(color=None, fill=(0.08, 0.08, 0.1), closePath=True)
                else:
                    sh.draw_polyline([fitz.Point(*q) for q in s * k])
                    sh.finish(color=(0.08, 0.08, 0.1), width=PEN_MM * k, lineCap=1, lineJoin=1, closePath=False)
                sh.commit()
                i += 1
    out.new_page(width=blank[0].rect.width, height=blank[0].rect.height)        # an extra empty page
    out.save(path)
    return [int(p) for p in order]


def photograph(pdf, folder, rng):
    import cv2
    import fitz
    files = []
    for i, page in enumerate(fitz.open(pdf)):
        pix = page.get_pixmap(dpi=150)
        im = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3][:, :, ::-1].copy()
        h, w = im.shape[:2]
        canvas = np.full((int(h * 1.3), int(w * 1.3), 3), (70, 80, 95), np.uint8)
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        j = lambda: rng.uniform(-0.04, 0.04) * w
        dst = np.float32([[0.15 * w + j(), 0.12 * h + j()], [1.12 * w + j(), 0.14 * h + j()],
                          [1.15 * w + j(), 1.15 * h + j()], [0.1 * w + j(), 1.13 * h + j()]])
        M = cv2.getPerspectiveTransform(src, dst)
        ph = cv2.warpPerspective(im, M, (canvas.shape[1], canvas.shape[0]), dst=canvas, borderMode=cv2.BORDER_TRANSPARENT)
        yy, xx = np.mgrid[0:ph.shape[0], 0:ph.shape[1]]
        light = 0.75 + 0.25 * (xx / ph.shape[1]) * (1 - 0.4 * yy / ph.shape[0])
        ph = np.clip(ph * light[..., None] + rng.normal(0, 5, ph.shape), 0, 255).astype(np.uint8)
        ph = cv2.GaussianBlur(ph, (3, 3), 0.8)
        if i % 2:
            ph = cv2.rotate(ph, cv2.ROTATE_180)
        f = os.path.join(folder, f"photo_{i}.jpg")
        cv2.imwrite(f, ph, [cv2.IMWRITE_JPEG_QUALITY, 82])
        files.append(f)
    rng.shuffle(files)
    return files


def keep_text(src, got):
    """simulated writers wrote their own CASIA text, not the printed one: keep what they wrote"""
    for k, d in got.items():
        if k in src:
            d["text"] = src[k]["text"]


def compare(sheet, P, docs):
    """drawn (P, mm) vs read (docs, cell units): items found, stroke counts, centre-line distance"""
    n_items, found, dist, cnt = 0, 0, [], []
    for pno, lst in P.items():
        for c, S in lst:
            n_items += 1
            d = docs.get(c["key"])
            if not d or len(d["samples"]) <= c["sample"]:
                continue
            found += 1
            u = c["w"] if c["kind"] == "box" else c["h"]
            R = [np.asarray([[p[0], p[1]] for p in s]) * u + [c["x"], c["y"]] for s in d["samples"][c["sample"]]["strokes"]]
            R = [r for r in R if len(r)]
            if not R:
                continue
            A, B = np.concatenate(S), np.concatenate(R)
            dd = np.sqrt(((A[:, None] - B[None]) ** 2).sum(-1))
            dist.append(0.5 * (dd.min(1).mean() + dd.min(0).mean()) / u)
            cnt.append((len(S), len(R)))
    c = np.array(cnt)
    return {"items": n_items, "found": found, "dist_mean": float(np.mean(dist)), "dist_p95": float(np.percentile(dist, 95)),
            "strokes_drawn": int(c[:, 0].sum()), "strokes_read": int(c[:, 1].sum())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", required=True)
    ap.add_argument("--no-photo", action="store_true")
    a = ap.parse_args()
    sheet, docs = load_docs(a.export)
    rng = np.random.default_rng(0)
    P = placed(sheet, docs, rng)
    name = os.path.basename(a.export.rstrip("/"))
    folder = f"runs/p11/test_read/{name}"
    os.makedirs(folder, exist_ok=True)
    pdf = os.path.join(folder, "filled.pdf")
    order = write_pdf(sheet, P, pdf, rng)
    res = {"sheet": sheet, "page_order": order}
    sh, got, extra = read_pdf(pdf)
    keep_text(docs, got)
    res["pdf"] = {**compare(sheet, P, got), **extra, "sheet_found": sh}
    save(name + "_pdf", sh, got, "pdf", extra)
    if not a.no_photo:
        files = photograph(pdf, folder, rng)
        sh, got, extra = read_photo(files)
        keep_text(docs, got)
        res["photo"] = {**compare(sheet, P, got), **extra, "sheet_found": sh}
        save(name + "_photo", sh, got, "photo", extra)
    json.dump(res, open(os.path.join(folder, "result.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
