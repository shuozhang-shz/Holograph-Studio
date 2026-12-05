"""P5a robustness of the PDF reader for apps other than the one the user exports from.
Real pages of the person (centre lines from p3.homework extract) are re-exported the way other
note apps do it, then read back with p3.homework:

  stroked   ink as stroked paths (GoodNotes-like), blue pen, ruled lines kept
  unruled   ink as stroked paths, no ruling lines at all (blank-page template): rows must be
            found from the ink itself (p3.homework.free_rows)

Checks: every stroke comes back (count, mean point distance), and rows found without rulings
agree with the ruled rows (purity: share of strokes in a found row that belong to its majority
ruled row; completeness: share of a ruled row's strokes that land in one found row).

  python -m p3.pdf_test --name me_auto --pages 12       # -> runs/p5/pdf_test.json
"""
import argparse
import json
import os
import pickle
import tempfile
from collections import Counter, defaultdict

import numpy as np

from p3.homework import PT_MM, _extract_one, rows_of


def write_pdf(page, path, rules=True, color=(0.1, 0.3, 0.8)):
    import fitz
    doc = fitz.open()
    w, h = (v / PT_MM for v in page["size_mm"])
    pg = doc.new_page(width=w, height=h)
    sh = pg.new_shape()
    if rules:
        for y in page["rules"]:
            sh.draw_line((20, y / PT_MM), (w - 20, y / PT_MM))
        sh.finish(color=(0.8, 0.8, 0.8), width=0.5)
    for s in page["strokes"]:
        pts = [fitz.Point(x / PT_MM, y / PT_MM) for x, y in s]
        if len(pts) == 1:
            pts = pts * 2
        sh.draw_polyline(pts)
        sh.finish(color=color, width=0.9, closePath=False, lineCap=1, lineJoin=1)
    sh.commit()
    doc.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="me_auto")
    ap.add_argument("--pages", type=int, default=12)
    a = ap.parse_args()
    pages = pickle.load(open(f"data/p3/{a.name}/pages.pkl", "rb"))
    rng = np.random.default_rng(0)
    pages = [pages[i] for i in rng.choice(len(pages), a.pages, replace=False) if len(pages[i]["strokes"]) > 50]
    res = defaultdict(list)
    tmp = tempfile.mkdtemp()
    for k, pg in enumerate(pages):
        ruled_rows = {id(s): r for r, S in rows_of(pg).items() for s in S}
        for mode in ("stroked", "unruled"):
            path = os.path.join(tmp, f"{k}_{mode}.pdf")
            write_pdf(pg, path, rules=(mode == "stroked"))
            back = _extract_one((path, 0))
            res[f"{mode}_count_ratio"].append(len(back["strokes"]) / len(pg["strokes"]))
            # point distance: strokes come back in order
            n = min(len(back["strokes"]), len(pg["strokes"]))
            d = [np.abs(back["strokes"][i].mean(0) - pg["strokes"][i].mean(0)).max() for i in range(n)]
            res[f"{mode}_centre_err_mm"].append(float(np.median(d)))
            if mode == "unruled":
                # map back strokes to originals by order (same order), compare row grouping
                found = rows_of(back)
                orig_of = {id(s): pg["strokes"][i] for i, s in enumerate(back["strokes"][:n])}
                pur, tot = 0, 0
                where = {}
                for r, S in found.items():
                    lab = [ruled_rows[id(orig_of[id(s)])] for s in S if id(s) in orig_of]
                    if not lab:
                        continue
                    c = Counter(lab).most_common(1)[0][1]
                    pur += c
                    tot += len(lab)
                    for s in S:
                        if id(s) in orig_of:
                            where[id(orig_of[id(s)])] = r
                res["unruled_row_purity"].append(pur / max(tot, 1))
                comp = []
                by_ruled = defaultdict(list)
                for s in pg["strokes"][:n]:
                    by_ruled[ruled_rows[id(s)]].append(where.get(id(s)))
                for v in by_ruled.values():
                    comp.append(Counter(v).most_common(1)[0][1] / len(v))
                res["unruled_row_completeness"].append(float(np.mean(comp)))
                res["unruled_rows_found_over_ruled"].append(len(found) / max(len(by_ruled), 1))
    # downstream: confident characters harvested from the ruled pages vs the same pages unruled
    from argparse import Namespace
    from p3.homework import harvest
    unruled = []
    for k, pg in enumerate(pages):
        b = _extract_one((os.path.join(tmp, f"{k}_unruled.pdf"), 0))
        b["file"] = pg["file"]
        unruled.append(b)
    counts = {}
    for mode, pp in (("ruled", pages), ("unruled", unruled)):
        pk = os.path.join(tmp, f"{mode}.pkl")
        pickle.dump(pp, open(pk, "wb"))
        oc = os.path.join(tmp, f"{mode}_chars.pkl")
        harvest(Namespace(pages=pk, out_chars=oc, recog="runs/b2/recog.pt", max_merge=8, w_geo=0.3, char_cost=1.0,
                          keep_p=0.9, freq=""))
        ch = pickle.load(open(oc, "rb"))
        counts[mode] = {"all": sum(map(len, ch.values())), "chinese": sum(len(v) for c, v in ch.items() if "一" <= c <= "鿿")}
    out = {k: {"mean": float(np.mean(v)), "min": float(np.min(v))} for k, v in res.items()}
    out["harvest"] = counts
    out["pages"] = len(pages)
    os.makedirs("runs/p5", exist_ok=True)
    json.dump(out, open("runs/p5/pdf_test.json", "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
