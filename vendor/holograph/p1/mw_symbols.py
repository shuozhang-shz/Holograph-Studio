"""Cut single-symbol trajectories out of MathWriting formulas.

symbols.jsonl names, for 6.4k symbols, the source ink and which of its traces form the
symbol. Those traces are kept as real pen trajectories for the letters, digits and
operators on the page. Run on the server, where the data lives.

Output pickle: {label: [{"src": sourceSampleId, "strokes": [(N, 2) arrays, y down]}]}

  python -m p1.mw_symbols --root data/mathwriting-2024 \
      --symbols <MathWriting>/symbols.jsonl --out data/p1/mw_symbols.pkl
"""
import argparse
import json
import os
import pickle
import xml.etree.ElementTree as ET
from collections import defaultdict

import numpy as np

NS = {"i": "http://www.w3.org/2003/InkML"}


def traces(path):
    """All traces in file order, empty ones included, so stroke indices line up."""
    out = []
    for tr in ET.parse(path).getroot().findall("i:trace", NS):
        txt = (tr.text or "").strip()
        out.append(np.array([[float(v) for v in p.split()[:2]] for p in txt.split(",")]) if txt else None)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--symbols", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    where = {}
    for split in ("train", "valid", "test"):
        d = os.path.join(args.root, split)
        if os.path.isdir(d):
            for f in os.listdir(d):
                where[f[:-6]] = os.path.join(d, f)
    bank, missing = defaultdict(list), 0
    for line in open(args.symbols):
        rec = json.loads(line)
        path = where.get(rec["sourceSampleId"])
        if path is None:
            missing += 1
            continue
        tr = traces(path)
        strokes = [tr[i] for i in rec["strokeIndices"] if i < len(tr) and tr[i] is not None]
        if strokes:
            bank[rec["label"]].append({"src": rec["sourceSampleId"], "strokes": [s.astype(np.float32) for s in strokes]})
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "wb") as f:
        pickle.dump(dict(bank), f)
    print(f"{sum(len(v) for v in bank.values())} symbols, {len(bank)} labels, {missing} with no source ink")


if __name__ == "__main__":
    main()
