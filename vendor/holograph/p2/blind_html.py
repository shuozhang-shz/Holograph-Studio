"""Build the blind-test page from runs/p2/blind (p2.blind render): one self-contained local file.
It shows CASIA handwriting (research use only): keep it local.

Part 1 (two-alternative): the real line and the p2 line of the same text; pick the real one.
Part 2 (single line): "were the Chinese characters and the digits written by the same person?"
         for real, p2, p1v3 and mismatch lines, balanced, each span shown at most once in the test.
Part 3 (formulas, p2.scenes blind): the user's real Chinese line above a generated formula line;
         "same person?" for the formula in the user's own glyphs, another user's, or the old pipeline.

  python3 p2/blind_html.py [--n1 40 --n2 60]   # -> runs/p2/blind/blind_test.html
"""
import argparse
import base64
import json
import os
import random

D = "runs/p2/blind"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n1", type=int, default=40)
    ap.add_argument("--n2", type=int, default=48)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    meta = json.load(open(os.path.join(D, "blind.json")))
    rnd = random.Random(args.seed)
    by_user = {}
    for k, e in meta.items():
        by_user.setdefault(e["user"], []).append(k)
    users = sorted(by_user)
    rnd.shuffle(users)
    part1 = []
    for w in users[:args.n1]:
        k = rnd.choice(by_user[w])
        part1.append({"id": k, "real_first": rnd.random() < 0.5})
    used = {t["id"] for t in part1}
    rest = [k for k in sorted(meta) if k not in used]
    rnd.shuffle(rest)
    conds = ["real", "p2", "p1v3", "mismatch"]
    n2 = min(args.n2, len(rest)) // 4 * 4
    part2 = [{"id": k, "cond": conds[i % 4]} for i, k in enumerate(rest[:n2])]
    rnd.shuffle(part2)
    imgs, files = {}, set()
    for t in part1:
        files |= {meta[t["id"]]["real"]["file"], meta[t["id"]]["p2"]["file"]}
    for t in part2:
        files.add(meta[t["id"]][t["cond"]]["file"])
    for f in files:
        imgs[f] = "data:image/png;base64," + base64.b64encode(open(os.path.join(D, f), "rb").read()).decode()
    sizes = {meta[k][c]["file"]: meta[k][c]["size"] for k in meta for c in conds}
    trials1 = [{"id": t["id"], "text": meta[t["id"]]["text"],
                "a": meta[t["id"]]["real" if t["real_first"] else "p2"]["file"],
                "b": meta[t["id"]]["p2" if t["real_first"] else "real"]["file"],
                "real": "a" if t["real_first"] else "b"} for t in part1]
    trials2 = [{"id": t["id"], "cond": t["cond"], "f": meta[t["id"]][t["cond"]]["file"]} for t in part2]
    trials3 = []
    fp = os.path.join(D, "formula.json")
    if os.path.exists(fp):
        for t in json.load(open(fp)):
            trials3.append({"id": t["id"], "cond": t["cond"], "f": t["file"]})
            sizes[t["file"]] = t["size"]
            imgs[t["file"]] = "data:image/png;base64," + base64.b64encode(open(os.path.join(D, t["file"]), "rb").read()).decode()
        rnd.shuffle(trials3)
    data = {"t1": trials1, "t2": trials2, "t3": trials3, "sizes": sizes, "version": f"blind-v2-seed{args.seed}"}
    html = open(os.path.join(os.path.dirname(__file__), "blind_template.html"), encoding="utf-8").read()
    html = html.replace("/*DATA*/", "const DATA = " + json.dumps(data, ensure_ascii=False) + ";\nconst IMG = "
                        + json.dumps(imgs) + ";")
    out = os.path.join(D, "blind_test.html")
    open(out, "w", encoding="utf-8").write(html)
    print("wrote", out, f"{os.path.getsize(out) / 1e6:.1f} MB; part 1 {len(trials1)} trials, part 2 {len(trials2)}, "
          f"part 3 {len(trials3)}")


if __name__ == "__main__":
    main()
