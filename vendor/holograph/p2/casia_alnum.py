"""Real CASIA writers' own isolated letters and digits (OLHWDB1.x, one sample per class), as
formula symbol pools: the control for p2.formula_eval (is a Chinese writer's Latin handwriting
itself harder for the MathWriting-trained recogniser?). Test-split writers only.

  python -m p2.casia_alnum      # -> data/p2/casia_alnum_pools.pkl {writer: {char: [strokes]}}
"""
import pickle

import numpy as np

from bench.b2_pot import Flat
from p2.formula_eval import ALNUM


def main():
    f = Flat()
    lab = np.array(f.labels)
    out = {}
    for i in np.flatnonzero(np.isin(lab, list(ALNUM))):
        w = int(f.writer[i])
        if f.split[w] == "train":
            continue
        s = f.strokes(int(i))
        if s and sum(len(x) for x in s) >= 2:
            out.setdefault(w, {})[lab[i]] = [[np.asarray(x, np.float64)[:, :2] for x in s]]
    out = {w: d for w, d in out.items() if len(d) >= 55}
    pickle.dump(out, open("data/p2/casia_alnum_pools.pkl", "wb"))
    print(len(out), "writers with >= 55 of 62 alphanumerics -> data/p2/casia_alnum_pools.pkl")


if __name__ == "__main__":
    main()
