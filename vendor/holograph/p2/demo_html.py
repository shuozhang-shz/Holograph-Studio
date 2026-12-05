"""Build the local showcase page from runs/p2/demo (images + demo.json + style.json) and the
benchmark JSONs. Images are embedded, so the page is one self-contained file. It shows CASIA
handwriting (research use only): keep it local, do not publish it.

  python3 p2/demo_html.py      # -> runs/p2/demo/showcase.html
"""
import base64
import json
import os
from collections import defaultdict

D = "runs/p2/demo"


def b64(f):
    ext = f.rsplit(".", 1)[1]
    mime = {"jpg": "image/jpeg", "png": "image/png"}[ext]
    return f"data:{mime};base64," + base64.b64encode(open(os.path.join(D, f), "rb").read()).decode()


def main():
    meta = json.load(open(os.path.join(D, "demo.json")))
    style = json.load(open(os.path.join(D, "style.json")))
    imgs = {}

    def ref(e):
        imgs[e["file"]] = b64(e["file"])
        return {"f": e["file"], "w": e["size"][0], "h": e["size"][1]}
    a32 = {w: {m: ref(e) for m, e in v.items()} for w, v in meta["a32"].items()}
    docs = {n: {w: {m: ref(e) for m, e in v.items()} for w, v in d.items()} for n, d in meta["docs"].items()}
    quiz = {w: {"text": e["text"], **{k: ref(e[k]) for k in ("real", "p2", "p1v3")}} for w, e in meta["quiz"].items()}
    real_page = {w: ref(e) for w, e in meta["real_page"].items()}
    sheets = {}
    for w, sh in meta["sheets"].items():
        sheets[w] = {"n": sh["n_kit_digits"]}
        for k in ("kit_zh", "kit_dg", "var", "gen_en"):
            if k in sh:
                imgs[sh[k]] = b64(sh[k])
                sheets[w][k] = sh[k]
    # style scatter: page value vs the user's real held-out pages
    feats = {"gap_cjk": "汉字后的字距（× 汉字高）", "slant_cjk": "汉字倾斜（度）"}
    scatter = {}
    for f in feats:
        scatter[f] = {m: [[w, v[m][f], v["real"][f]] for w, v in sorted(style.items())
                          if v["n_real"][f] >= 3 and v[m][f] == v[m][f] and v["real"][f] == v["real"][f]]
                      for m in ("p1v3", "p2")}
    # B1 writer-count curve
    nc = json.load(open("runs/bench/b1_ncurve.json"))["runs"]
    g = defaultdict(list)
    for r in nc:
        g[r["n_writers"]].append(r)
    b1 = [[n, sum(r["zh15_test_retrieval"] for r in rs) / len(rs), sum(r["zh15_borrow_centred"] for r in rs) / len(rs)]
          for n, rs in sorted(g.items())]
    pts = {}
    for f in ("runs/bench/b3_letters_a.json", "runs/bench/b3_letters_b.json"):
        for p in json.load(open(f))["points"]:
            pts[p["k"]] = [p["k"], p["borrow"], p["sdt_own"]]
    b3 = [pts[k] for k in sorted(pts)]
    ev = json.load(open("runs/p2/eval_v2.json"))
    metrics = {
        "auc": {m: [ev["consistency"][m]["auc_real_vs"], *ev["consistency"][m]["ci95"]] for m in ("p1v3", "p2_nostyle", "p2", "mismatch")},
        "rank": {m: ev["identity"][m]["rank"] for m in ("p1v3", "p2_nostyle", "p2")},
        "leg": {m: ev["independent_recog"][m] for m in ("p1v3", "p2_nostyle", "p2")},
    }
    b2 = [["大小", 0.51, 0.80], ["宽度", 0.47, 0.79], ["宽高比", 0.38, 0.60], ["倾斜", 0.34, 0.62],
          ["速度", 0.44, 0.74], ["转折", 0.35, 0.64], ["墨量", 0.50, 0.78]]
    scenes = {}
    if os.path.exists(os.path.join(D, "scenes.json")):
        for n, e in json.load(open(os.path.join(D, "scenes.json"))).items():
            scenes[n] = {"title": e["title"], "pages": {w: {m: ref(x) for m, x in v.items()} for w, v in e["pages"].items()}}
    ftypes = {}
    if os.path.exists("runs/p2/formula_eval_types.json"):
        fe = json.load(open("runs/p2/formula_eval_types.json"))
        ftypes = {"overall": {k: fe[k]["exprate"] for k in ("real", "p1", "p2", "casia_real")}, "n": fe["scored"],
                  "by_type": fe["by_type"]}
    data = {"scenes": scenes, "ftypes": ftypes, "a32": a32, "docs": docs, "quiz": quiz, "real_page": real_page, "sheets": sheets, "users": meta["users"],
            "scatter": scatter, "feats": feats, "b1": b1, "b3": b3, "b2": b2, "metrics": metrics}
    html = open(os.path.join(os.path.dirname(__file__), "demo_template.html"), encoding="utf-8").read()
    html = html.replace("/*DATA*/", "const DATA = " + json.dumps(data, ensure_ascii=False) + ";\nconst IMG = "
                        + json.dumps(imgs) + ";")
    out = os.path.join(D, "showcase.html")
    open(out, "w", encoding="utf-8").write(html)
    print("wrote", out, f"{os.path.getsize(out) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
