"""P7/P8: the MathWriting symbol pool (data/p1/mw_symbols_all.pkl) has 5 samples per symbol from one
consistent group (P1); some are hard to read alone (one \\zeta looks like a looped e, another like
\\ell). Read every sample on its own with the MathWriting recogniser and keep those read back as
their symbol (all of them when none is).

  python -m p7.clean_pool       # -> data/p7/mw_symbols_clean.pkl, runs/p7/clean_pool.json   (GPU)
"""
import json
import os
import pickle
import warnings

import numpy as np


def main():
    import torch
    from p1.eval_formulas import to_seq
    from recog.model import Recognizer
    from recog.train import exprate
    warnings.filterwarnings("ignore")
    data = pickle.load(open("data/mw_graves.pkl", "rb"))
    vocab, std = data["vocab"], data["std"]
    idx = {t: i for i, t in enumerate(vocab)}
    pool = pickle.load(open("data/p1/mw_symbols_all.pkl", "rb"))
    ck = torch.load("runs/recog_mw/best.pt", map_location="cuda", weights_only=False)
    model = Recognizer(len(ck["vocab"]) + 2).to("cuda")
    model.load_state_dict(ck["model"])
    items, where = [], []
    for lab, ss in pool.items():
        if lab not in idx:
            continue
        for k, s in enumerate(ss):
            strokes = [np.asarray(q, np.float64) for q in s]
            items.append(([idx[lab]], to_seq(strokes, std)))
            where.append((lab, k))
    _, _, preds = exprate(model, items, std, len(vocab) + 2, "cuda")
    ok = {}
    for (lab, k), p in zip(where, preds):
        ok.setdefault(lab, []).append(list(p) == [idx[lab]])
    clean, report = {}, {}
    for lab, ss in pool.items():
        flags = ok.get(lab)
        if flags is None:
            clean[lab] = ss
            continue
        keep = [s for s, f in zip(ss, flags) if f]
        clean[lab] = keep if len(keep) >= 2 else ss       # too few read back: the isolated reading is no guide
        report[lab] = {"n": len(ss), "read": int(sum(flags)), "kept": len(clean[lab])}
    os.makedirs("data/p7", exist_ok=True)
    pickle.dump(clean, open("data/p7/mw_symbols_clean.pkl", "wb"))
    os.makedirs("runs/p7", exist_ok=True)
    json.dump(report, open("runs/p7/clean_pool.json", "w"), indent=1)
    dropped = {l: r for l, r in report.items() if r["kept"] < r["n"]}
    none = [l for l, r in report.items() if r["read"] == 0]
    print(f"{len(report)} symbols checked, {sum(r['n'] - r['kept'] for r in report.values())} samples dropped "
          f"in {len(dropped)} symbols; read by none (kept as they were): {len(none)} {none[:30]}")
    print("dropped:", {l: f"{r['kept']}/{r['n']}" for l, r in list(dropped.items())[:60]})


if __name__ == "__main__":
    main()
