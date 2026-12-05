"""P5d: how a written page looks. The writer gives the ink coverage (alpha, 300 dpi) and the paper
template; this turns them into

  ipad   what an iPad notes app exports: flat template colour, crisp anti-aliased ink, no noise
  scan   a flatbed scan of real paper: paper fibre texture, ink that soaked in a little (bleed,
         uneven density), a slight skew, the scanner's gentle light falloff, sensor noise, JPEG
  photo  a phone photo of the paper on a desk: perspective, the page edge and the desk around it,
         uneven light with a soft shadow, warm colour cast, slight defocus, noise, JPEG

  python -m p3.look --demo runs/p5/look_demo      # the three looks of one page
"""
import argparse
import math

import cv2
import numpy as np
from PIL import Image

INK_IPAD = (18, 18, 20)
DESKS = [(178, 140, 102), (205, 200, 192), (112, 84, 62), (150, 148, 144), (190, 170, 140)]
INK_PAPER = {"black": (28, 28, 34), "blue": (30, 44, 110), "gel": (22, 24, 40)}


def _paper_base(spec, H, W, light=None):
    from p1.page import PAPER, draw_paper
    col = np.array(spec.get("color", PAPER) if spec else PAPER, np.float32)
    paper = np.broadcast_to(col, (H, W, 3)).astype(np.float32)
    if light is not None:
        paper = paper * light[..., None]
    paper = np.clip(paper, 0, 255).astype(np.uint8)
    if spec:
        paper = draw_paper(paper, spec, light if light is not None else np.ones((H, W), np.float32))
    return paper.astype(np.float32)


def _fibre(H, W, rng, strength):
    """Paper grain: smooth low-frequency blotches plus fine fibres."""
    low = cv2.resize(rng.normal(0, 1, (H // 64 + 2, W // 64 + 2)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    mid = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 3.0)
    fine = rng.normal(0, 1, (H, W)).astype(np.float32)
    fib = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), sigmaX=6.0, sigmaY=0.7)
    return strength * (0.9 * low + 2.2 * mid / (mid.std() + 1e-6) * 0.5 + 0.6 * fine + 1.2 * fib / (fib.std() + 1e-6))


def _ink_on_paper(alpha, rng, bleed=0.8):
    """Real ink: spreads a little into the paper, is not equally dense everywhere."""
    a = alpha.astype(np.float32) / 255.0
    a = cv2.GaussianBlur(a, (0, 0), bleed)
    a = np.clip(a * 1.25, 0, 1)
    dens = cv2.resize(rng.uniform(0.82, 1.0, (alpha.shape[0] // 24 + 2, alpha.shape[1] // 24 + 2)).astype(np.float32),
                      (alpha.shape[1], alpha.shape[0]), interpolation=cv2.INTER_CUBIC)
    grain = 1 - 0.12 * np.clip(rng.normal(0, 1, alpha.shape).astype(np.float32), 0, 3)
    return np.clip(a * dens * grain, 0, 1)


def ipad(alpha, spec, seed=0):
    H, W = alpha.shape
    paper = _paper_base(spec, H, W)
    a = alpha.astype(np.float32)[..., None] / 255.0
    out = paper * (1 - a) + np.array(INK_IPAD, np.float32) * a
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def scan(alpha, spec, seed=0, ink="gel"):
    rng = np.random.default_rng(seed)
    H, W = alpha.shape
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    light = 1.0 - 0.025 * ((xx / W - 0.5) ** 2 * 2 + (yy / H - 0.5) ** 2) - 0.03 * np.clip(1 - xx / (0.04 * W), 0, 1) ** 2
    paper = _paper_base(spec, H, W, light) * 0.985 + 3.0
    paper += _fibre(H, W, rng, 1.3)[..., None]
    a = _ink_on_paper(alpha, rng, bleed=0.7)[..., None]
    inkc = np.array(INK_PAPER[ink], np.float32)
    out = paper * (1 - 0.94 * a) + inkc * 0.94 * a
    # a slight skew, as the sheet lay on the glass
    ang = rng.uniform(-0.6, 0.6)
    M = cv2.getRotationMatrix2D((W / 2, H / 2), ang, 1.0)
    out = cv2.warpAffine(out, M, (W, H), borderMode=cv2.BORDER_CONSTANT, borderValue=(238, 238, 236))
    out += rng.normal(0, 2.0, out.shape).astype(np.float32)
    out = cv2.GaussianBlur(out, (0, 0), 0.6)
    return _jpeg(out, 82)


def photo(alpha, spec, seed=0, ink="gel"):
    rng = np.random.default_rng(seed)
    H, W = alpha.shape
    # the page itself, as on paper
    paper = _paper_base(spec, H, W) * 0.97
    paper += _fibre(H, W, rng, 1.6)[..., None]
    a = _ink_on_paper(alpha, rng, bleed=0.9)[..., None]
    inkc = np.array(INK_PAPER[ink], np.float32)
    page = paper * (1 - 0.92 * a) + inkc * 0.92 * a
    # paper does not lie flat: a gentle bulge, stronger towards the free edge
    yy0, xx0 = np.mgrid[0:H, 0:W].astype(np.float32)
    amp = rng.uniform(0.002, 0.006) * H
    page = cv2.remap(page, xx0, yy0 - amp * np.sin(np.pi * xx0 / W) * (0.3 + 0.7 * yy0 / H), cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)
    shade = 1 - 0.05 * np.cos(np.pi * xx0 / W) ** 2 * rng.uniform(0.5, 1.0)        # the bulge catches light unevenly
    page *= shade[..., None]
    # into a larger frame: desk around the page, perspective of a hand-held phone
    s = 0.86
    OW, OH = int(W * 1.0), int(H * 1.0)
    w, h = W * s, H * s
    cx, cy = OW / 2 + rng.uniform(-0.02, 0.02) * OW, OH / 2 + rng.uniform(-0.015, 0.015) * OH
    jit = lambda: rng.uniform(-0.035, 0.035)
    tilt = rng.uniform(-0.03, 0.03)          # top edge narrower or wider (phone not parallel)
    dst = np.float32([[cx - w / 2 * (1 - tilt) + jit() * w, cy - h / 2 + jit() * h * 0.5],
                      [cx + w / 2 * (1 - tilt) + jit() * w, cy - h / 2 + jit() * h * 0.5],
                      [cx + w / 2 * (1 + tilt) + jit() * w, cy + h / 2 + jit() * h * 0.5],
                      [cx - w / 2 * (1 + tilt) + jit() * w, cy + h / 2 + jit() * h * 0.5]])
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    M = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(page, M, (OW, OH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    mask = cv2.warpPerspective(np.ones((H, W), np.float32), M, (OW, OH), flags=cv2.INTER_LINEAR)
    desk_col = np.array(DESKS[rng.integers(len(DESKS))], np.float32) * rng.uniform(0.9, 1.08)
    desk = np.broadcast_to(desk_col, (OH, OW, 3)).astype(np.float32).copy()
    grain = cv2.resize(rng.normal(0, 1, (OH // 12, 4)).astype(np.float32), (OW, OH), interpolation=cv2.INTER_CUBIC)
    grain = cv2.GaussianBlur(grain + 0.3 * rng.normal(0, 1, (OH, OW)).astype(np.float32), (0, 0), sigmaX=30, sigmaY=3)
    desk *= (1 + 0.022 * grain / (grain.std() + 1e-6))[..., None]
    # the page casts a soft shadow on the desk
    sh = cv2.GaussianBlur(cv2.warpAffine(mask, np.float32([[1, 0, 10], [0, 1, 14]]), (OW, OH)), (0, 0), 18)
    desk *= (1 - 0.45 * sh)[..., None]
    img = warped * mask[..., None] + desk * (1 - mask[..., None])
    # uneven light: a brighter side, a darker corner, a soft shadow of the phone/hand
    yy, xx = np.mgrid[0:OH, 0:OW].astype(np.float32)
    gx, gy = rng.uniform(-1, 1), rng.uniform(-1, 1)
    light = 1.0 + 0.10 * (gx * (xx / OW - 0.5) + gy * (yy / OH - 0.5)) * 2
    light -= 0.10 * (((xx - OW * rng.uniform(0.3, 0.7)) / OW) ** 2 + ((yy - OH * rng.uniform(0.3, 0.7)) / OH) ** 2)
    sx, sy, sr = OW * rng.uniform(0.6, 1.0), OH * rng.uniform(0.7, 1.1), OW * rng.uniform(0.25, 0.4)
    blob = np.exp(-(((xx - sx) ** 2 + (yy - sy) ** 2) / (2 * sr ** 2)))
    light -= rng.uniform(0.10, 0.22) * blob
    light *= 1 - 0.18 * (((xx - OW / 2) / OW) ** 2 + ((yy - OH / 2) / OH) ** 2) * 2      # lens vignette
    img = img * light[..., None]
    # warm indoor light, slight defocus, sensor noise
    img = img * np.array([1.03, 1.0, 0.92], np.float32)
    img = cv2.GaussianBlur(img, (0, 0), rng.uniform(0.9, 1.4))
    img += rng.normal(0, 3.0, img.shape).astype(np.float32)
    # phone photos are smaller than a 300 dpi page
    img = cv2.resize(np.clip(img, 0, 255), (int(OW * 0.62), int(OH * 0.62)), interpolation=cv2.INTER_AREA)
    return _jpeg(img, 85)


def _jpeg(img, q):
    ok, buf = cv2.imencode(".jpg", np.clip(img, 0, 255).astype(np.uint8)[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, q])
    return Image.fromarray(cv2.imdecode(buf, cv2.IMREAD_COLOR)[..., ::-1])


LOOKS = {"ipad": ipad, "scan": scan, "photo": photo}


def make(alpha, spec, look, seed=0):
    return LOOKS[look](alpha, spec, seed)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", required=True)
    a = ap.parse_args()
    from p1.page import H, PAPERS, W
    alpha = np.zeros((H, W), np.uint8)
    for k in range(40):
        y = 300 + k * 80
        cv2.putText(alpha, "handwriting look test 12345", (300, y), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 2.0, 255, 4, cv2.LINE_AA)
    for look in LOOKS:
        make(alpha, PAPERS["ruled_cream"], look, 3).save(f"{a.demo}_{look}.jpg", quality=92)


if __name__ == "__main__":
    main()
