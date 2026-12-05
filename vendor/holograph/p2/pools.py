"""Per-user symbol pools for the TeX formula writer (p1.formula.Writer). No heavy imports, so
both the page composer and p2.formula_eval use it."""
import numpy as np

ALNUM = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def user_pool(default, own_warp, kit_digits, en, digits=True, letters=True, ops=None, words=None):
    """default: MathWriting pool {label: [sample]}; own_warp: guarded warps of the kit digits
    (P3: and of the letters the user wrote); en: SDT English variants {char: [strokes]} styled by
    the user's own glyphs; ops: P3 {latex label: [strokes]} of the user's own symbols."""
    pool = dict(default)
    for c in ALNUM:
        if en.get(c) and (letters if c.isalpha() else digits):
            pool[c] = [[np.asarray(s, np.float64) for s in g] for g in en[c]]
        if c.isalpha() and letters and own_warp.get(c):
            pool[c] = own_warp[c]
    for label, v in (ops or {}).items():
        if v:
            pool[label] = v
    for w, v in (words or {}).items():          # P5: operator names written joined (p3.words)
        if v:
            pool["word:" + w] = v
    if not digits:
        return pool
    own = {}
    for c, s in kit_digits:
        own.setdefault(c, []).append(s)
    for c in "0123456789":
        if own_warp.get(c):
            pool[c] = own_warp[c]
        elif own.get(c):
            pool[c] = own[c]
    return pool
