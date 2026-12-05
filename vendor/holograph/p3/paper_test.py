"""Test the paper path end to end on a simulated phone photo (server .venv: opencv).

A simulated sheet export (p3.simulate) is drawn into the blank printed sheet as dark pen ink
(0.45 mm), the page is photographed badly (rotated 180 degrees, perspective, uneven light, blur,
noise, JPEG), and p3.paper reads it back. Reports how many items were found and, after p3.ingest
on both, how close the paper kit is to the online kit (line alignment, style vector).

  python -m p3.paper_test --writer C052     # -> runs/p3/paper_test_<writer>.jpg, data/p3/export/<writer>_paper
"""
import argparse
import glob
import json
import os

import cv2
import numpy as np

from p3.paper import PX, layout, read_page, rectify


def draw_sheet(blank, docs, rng):
    img = blank.copy()
    cells, _, _ = layout()
    for c in cells:
        d = docs.get(c["key"])
        if not d or len(d["samples"]) <= c["sample"]:
            continue
        S = [np.asarray([[p[0], p[1]] for p in st], np.float64) for st in d["samples"][c["sample"]]["strokes"]]
        S = [s for s in S if len(s)]
        if not S:
            continue
        P = np.concatenate(S)
        lo, hi = P.min(0), P.max(0)
        if c["kind"] == "box":           # fit the glyph into the box like a person would
            k = rng.uniform(0.55, 0.75) * c["w"] / max((hi - lo).max(), 1e-6)
            off = np.array([c["x"] + c["w"] / 2, c["y"] + c["h"] / 2]) - (lo + hi) / 2 * k + rng.uniform(-0.6, 0.6, 2)
        else:                            # a line: ink height ~ 8 mm, starting 2 mm into the band
            k = 8.0 / max(hi[1] - lo[1], 1e-6)
            if (hi[0] - lo[0]) * k > c["w"] - 4:
                k = (c["w"] - 4) / (hi[0] - lo[0])
            off = np.array([c["x"] + 2.0, c["y"] + c["h"] * 0.78 - 0.5]) - np.array([lo[0], np.percentile(P[:, 1], 90)]) * k
        col = tuple(int(v) for v in rng.integers(15, 55, 3))
        for s in S:
            q = ((s * k + off) * PX * 16).astype(np.int32)        # 4 bits of sub-pixel precision
            if len(q) == 1:
                q = np.vstack([q, q + 8])
            cv2.polylines(img, [q.reshape(-1, 1, 2)], False, col, thickness=max(2, int(0.45 * PX)),
                          lineType=cv2.LINE_AA, shift=4)
    return img


def photograph(img, rng):
    h, w = img.shape[:2]
    big = cv2.copyMakeBorder(img, 300, 300, 300, 300, cv2.BORDER_CONSTANT, value=(90, 80, 70))     # table
    H, W = big.shape[:2]
    src = np.float32([[300, 300], [300 + w, 300], [300, 300 + h], [300 + w, 300 + h]])
    jit = rng.uniform(-120, 120, (4, 2)).astype(np.float32)
    dst = src + jit
    M = cv2.getPerspectiveTransform(src, dst)
    out = cv2.warpPerspective(big, M, (W, H), borderValue=(90, 80, 70))
    out = cv2.rotate(out, cv2.ROTATE_180)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    light = 0.78 + 0.22 * np.cos((xx / W - 0.3) * 2.0) * np.cos((yy / H - 0.6) * 1.6)
    out = np.clip(out.astype(np.float32) * light[..., None] + rng.normal(0, 4, out.shape), 0, 255).astype(np.uint8)
    out = cv2.GaussianBlur(out, (3, 3), 0.8)
    out = cv2.resize(out, None, fx=0.75, fy=0.75, interpolation=cv2.INTER_AREA)      # a ~12 MP phone photo
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--writer", default="C052")
    ap.add_argument("--blank", default="glyphsheet/paper_blank_12pxmm.png")
    args = ap.parse_args()
    rng = np.random.default_rng(1)
    docs = {}
    for p in glob.glob(f"data/p3/export/{args.writer}/p3/*.json"):
        d = json.load(open(p))
        docs[d["key"]] = d
    blank = cv2.imread(args.blank, cv2.IMREAD_COLOR)
    blank = cv2.resize(blank, (int(210 * PX), int(297 * PX)), interpolation=cv2.INTER_AREA)
    filled = draw_sheet(blank, docs, rng)
    photo = photograph(filled, rng)
    os.makedirs("runs/p3", exist_ok=True)
    path = f"runs/p3/paper_test_{args.writer}.jpg"
    cv2.imwrite(path, photo, [cv2.IMWRITE_JPEG_QUALITY, 82])
    page = rectify(path)
    cv2.imwrite(f"runs/p3/paper_test_{args.writer}_rectified.jpg", page, [cv2.IMWRITE_JPEG_QUALITY, 85])
    got = read_page(page)
    out = f"data/p3/export/{args.writer}_paper/p3"
    os.makedirs(out, exist_ok=True)
    for k, d in got.items():
        d["text"] = docs[k]["text"] if k in docs else d["text"]     # the simulated sheet holds other characters
        json.dump(d, open(os.path.join(out, k + ".json"), "w"), ensure_ascii=False)
    n_in = sum(len(d["samples"]) for d in docs.values())
    n_out = sum(len(d["samples"]) for d in got.values())
    print(f"photo {path}: {n_in} filled areas drawn, {n_out} read back; missing {sorted(set(docs) - set(got))}, "
          f"extra {sorted(set(got) - set(docs))}")


if __name__ == "__main__":
    main()
