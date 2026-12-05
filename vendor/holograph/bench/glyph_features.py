"""Shape and motion features of one handwritten character (numpy only, no torch: the writer imports this)."""
import numpy as np


def char_features(strokes):
    """Shape and motion features of one character from its strokes (pen units)."""
    P = np.concatenate(strokes)
    x0, y0 = P.min(0)
    x1, y1 = P.max(0)
    h, w = max(y1 - y0, 1e-3), max(x1 - x0, 1e-3)
    segs = [np.diff(s, axis=0) for s in strokes if len(s) > 1]
    d = np.concatenate(segs) if segs else np.zeros((0, 2))
    L = np.linalg.norm(d, axis=1)
    vert = (L > 0) & (np.abs(d[:, 1]) > np.abs(d[:, 0]) * np.tan(np.radians(55)))
    slant = float(np.degrees(np.average(-np.arctan(d[vert, 0] / d[vert, 1]), weights=L[vert]))) if vert.sum() >= 2 else np.nan
    turn = []
    for g in segs:
        if len(g) >= 2:
            a = np.arctan2(g[:, 1], g[:, 0])
            da = np.abs((np.diff(a) + np.pi) % (2 * np.pi) - np.pi)
            turn.append(da)
    turn = np.concatenate(turn) if turn else np.zeros(0)
    pen_up = sum(np.linalg.norm(strokes[t + 1][0] - strokes[t][-1]) for t in range(len(strokes) - 1))
    return {"x0": float(x0), "x1": float(x1), "y0": float(y0), "y1": float(y1), "h": float(h), "w": float(w),
            "n_strokes": len(strokes), "ink": float(L.sum()), "slant": slant,
            "step": float(np.median(L[L > 0])) if (L > 0).any() else np.nan,     # sampling is time-uniform: ~ pen speed
            "turn": float(turn.mean()) if len(turn) else np.nan,                  # curvature per sample
            "pen_up": float(pen_up)}
