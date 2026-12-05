"""How legible is p1.formula on real formulas?

Takes MathWriting test formulas, writes each one with p1.formula (TeX layout +
selected handwritten symbols), and reads the result with the recognizer. The same
formulas' real ink is scored alongside, so the two numbers compare directly. Formulas
mathtext cannot lay out (matrices, \\begin{...}, some macros) are counted and skipped.

  python -m p1.eval_formulas --data data/mw_graves.pkl --recog runs/recog_mw/best.pt --n 200
"""
import argparse
import json
import pickle
import random
import warnings

import numpy as np
import torch

from recog.model import Recognizer
from recog.train import exprate
from .formula import Writer, hand_layout


def join(tokens):
    """Tokens back to LaTeX as people type it. mathtext does not attach a script written
    "x ^ { 2 }", so spaces go only where TeX needs them: after a control word that is
    followed by a letter."""
    out = ""
    for t in tokens:
        if out and t[:1].isalpha() and out.split("\\")[-1].isalpha() and "\\" in out[-12:]:
            out += " "
        out += t
    return out


def to_seq(strokes, std):
    """Strokes in px -> the (dx, dy, eos) format of graves.data, scaled like real ink:
    unit = median stroke size, offsets divided by the training std."""
    size = np.median([np.ptp(s, axis=0).max() for s in strokes]) or 1.0
    pts = np.concatenate(strokes) / size
    eos = np.zeros(len(pts), np.float32)
    eos[np.cumsum([len(s) for s in strokes]) - 1] = 1
    off = np.diff(pts, axis=0, prepend=np.zeros((1, 2)))
    off[0] = 0
    return np.concatenate([off / std, eos[:, None]], 1).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--recog", required=True)
    ap.add_argument("--symbols", default="data/p1/mw_symbols_all.pkl")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--split", default="test")
    ap.add_argument("--out", default=None)
    ap.add_argument("--shrink", type=float, default=0.7, help="script size factor (TeX 0.7)")
    ap.add_argument("--sup", type=float, default=1.0, help="superscript raise, x TeX's")
    ap.add_argument("--sub", type=float, default=1.0, help="subscript drop, x TeX's")
    ap.add_argument("--imitate", action="store_true",
                    help="write each formula in a random MathWriting writer's own symbols (p1.imitate)")
    ap.add_argument("--features", default="data/p1/mw_features.pkl")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    hand_layout(args.shrink, args.sup, args.sub)

    data = pickle.load(open(args.data, "rb"))
    vocab, std = data["vocab"], data["std"]
    items = random.Random(1).sample(data[args.split], args.n)    # same subset as recog.score
    default = pickle.load(open(args.symbols, "rb"))
    writer = Writer(default, seed=0)
    writers, own_share = [], []
    if args.imitate:
        from .imitate import by_writer
        writers = [own for own in by_writer(pickle.load(open(args.features, "rb"))).values() if len(own) >= 8]
        pick = random.Random(2)

    real, fake, failed, missing = [], [], 0, 0
    for ids, seq in items:
        latex = join([vocab[t] for t in ids])
        if writers:
            own = pick.choice(writers)
            pool = dict(default)
            pool.update({lab: [r["strokes"] for r in rows] for lab, rows in own.items()})
            writer = Writer(pool, seed=0, slant=0.0)
        try:
            strokes, miss = writer.strokes(latex)
            if writers:
                own_share.append(sum(l in own for l in writer.last_labels) / max(len(writer.last_labels), 1))
        except Exception:
            failed += 1
            continue
        if miss or not strokes:
            missing += 1
            continue
        real.append((ids, seq))
        fake.append((ids, to_seq(strokes, std)))
    ck = torch.load(args.recog, map_location=args.device, weights_only=False)
    model = Recognizer(len(ck["vocab"]) + 2).to(args.device)
    model.load_state_dict(ck["model"])
    er_r, ter_r, pr = exprate(model, real, std, len(vocab) + 2, args.device)
    er_f, ter_f, pf = exprate(model, fake, std, len(vocab) + 2, args.device)
    print(f"shrink {args.shrink} sup {args.sup} sub {args.sub} | {args.split} {args.n} formulas: "
          f"{failed} mathtext could not lay out, {missing} use a symbol with no handwriting, {len(fake)} scored")
    if writers:
        print(f"imitating {len(writers)} writers; on average {np.mean(own_share):.0%} of a formula's symbols "
              f"are the imitated writer's own")
    print(f"real ink        ExpRate {er_r:.3f}  token error rate {ter_r:.3f}")
    print(f"p1.formula ink  ExpRate {er_f:.3f}  token error rate {ter_f:.3f}")
    if args.out:
        words = lambda t: " ".join(vocab[i] for i in t if i < len(vocab))
        json.dump({"split": args.split, "shrink": args.shrink, "sup": args.sup, "sub": args.sub, "n": args.n, "failed": failed, "missing": missing, "scored": len(fake),
                   "real": {"exprate": er_r, "ter": ter_r}, "p1": {"exprate": er_f, "ter": ter_f},
                   "examples": [{"label": words(i), "real": words(a), "p1": words(b)}
                                for (i, _), a, b in list(zip(fake, pr, pf))[:40]]},
                  open(args.out, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
