"""How unsteady are Latin letters next to each other, in the person's pages and in generated English?

  python -m p7.latin_jitter --name me_auto

Real: every segmented character of the person's pages (style.pkl rows). Runs of >= 2 Latin letters
that touch or nearly touch (gap < 0.6 x-height) on one row. For the x-height letters of a run
(a c e m n o r s u v w x z, no ascender, no descender):
  base  sd of their bottoms / the run's median x-height
  size  sd of log(height)
  run_size  sd over runs of a row of log(median x-height): how much words differ in size
Generated: the same on the page writer's English (several paragraphs of tests/courses English).
Also the row start: sd of the first glyph's x over the lines of a paragraph / x-height.
"""
import argparse
import collections
import pickle

import numpy as np

XH = set("acemnorsuvwxz")


def stats(runs):
    """runs: [[(ch, (x0, y0, x1, y1))]] -> base sd, size sd (x-height letters), run size sd"""
    bsd, ssd, runh = [], [], []
    for r in runs:
        xs = [(c, b) for c, b in r if c in XH]
        if len(xs) < 2:
            continue
        h = np.array([b[3] - b[1] for _, b in xs])
        hm = np.median(h)
        if hm <= 0:
            continue
        bsd.append(np.std([b[3] for _, b in xs]) / hm)
        ssd.append(np.std(np.log(h)))
        runh.append(hm)
    return {"runs": len(bsd), "base_sd": float(np.median(bsd)) if bsd else None,
            "size_sd": float(np.median(ssd)) if ssd else None}


def real_runs(name):
    st = pickle.load(open(f"data/p3/{name}/style.pkl", "rb"))
    rows = collections.defaultdict(list)
    for c in st["rows"]:
        rows[(c["page"], c["line"])].append(c)
    runs = []
    for r in rows.values():
        r.sort(key=lambda c: c["pos"])
        cur = []
        for c in r:
            b = (c["x0"], c["y0"], c["x1"], c["y1"])
            if c["kind"] == "latin" and c.get("top1", True) is not False and len(c["ch"]) == 1:
                if cur and b[0] - cur[-1][1][2] > 0.6 * max(cur[-1][1][3] - cur[-1][1][1], 1e-6):
                    runs.append(cur)
                    cur = []
                cur.append((c["ch"], b))
            else:
                if cur:
                    runs.append(cur)
                cur = []
        if cur:
            runs.append(cur)
    return [r for r in runs if len(r) >= 2]


def gen_runs(name, texts, seeds=3):
    import p1.formula
    from p3.write import Doc, Profile
    p1.formula.ENGINE = "tex"
    prof = Profile(name)
    runs, starts = [], []
    for sd in range(seeds):
        d = Doc(prof, "blank", sd)
        d.build([("p", t) for t in texts])
        for p in d.pages:
            lines = collections.defaultdict(list)
            for g in p.glyphs:
                if g.get("kind") == "math" or not g.get("strokes"):
                    continue
                P = np.concatenate(g["strokes"])
                lines[g["line"]].append((g["ch"], (P[:, 0].min(), P[:, 1].min(), P[:, 0].max(), P[:, 1].max())))
            xh = []
            for ln in lines.values():
                ln.sort(key=lambda t: t[1][0])
                cur = []
                for ch, b in ln:
                    if ch.isascii() and ch.isalpha():
                        if cur and b[0] - cur[-1][1][2] > 0.6 * max(cur[-1][1][3] - cur[-1][1][1], 1e-6):
                            runs.append(cur)
                            cur = []
                        cur.append((ch, b))
                    else:
                        if cur:
                            runs.append(cur)
                        cur = []
                if cur:
                    runs.append(cur)
                if ln:
                    starts.append(ln[0][1][0])
                    xh += [b[3] - b[1] for c, b in ln if c in XH]
            if len(starts) > 2 and xh:
                pass
    return [r for r in runs if len(r) >= 2]


TEXTS = ["Solution. By the ratio test the series converges because the limit of the ratio of consecutive terms is smaller than one.",
         "A point charge sits at the center of a sphere of radius R. Find the electric flux through the sphere and the field at distance r.",
         "The charge on the capacitor grows exponentially, so after two time constants we have almost all of the final charge.",
         "Taking the Laplace transform of both sides and using partial fractions gives the impulse response of the system."]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    a = ap.parse_args()
    print("real     ", stats(real_runs(a.name)))
    print("generated", stats(gen_runs(a.name, TEXTS)))


if __name__ == "__main__":
    main()
