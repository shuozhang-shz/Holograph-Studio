"""P10: pre-generate each preset's Chinese glyph library, so writing homework needs no GPU for the
common characters: the 3500 most common characters (CASIA text frequency first, then GB2312 level 1
in code order), drafts filtered by the recogniser exactly as on demand (Profile.ensure).

  python -m p10.library --only neat hurried ...     # GPU:, one GPU per call
"""
import argparse
import json


def common(n=3500):
    freq = json.load(open("data/p3/casia_char_freq.json"))
    out = sorted(freq, key=lambda c: -freq[c])
    seen = set(out)
    for hi in range(0xB0, 0xD8):
        for lo in range(0xA1, 0xFF):
            try:
                c = bytes([hi, lo]).decode("gb2312")
            except UnicodeDecodeError:
                continue
            if c not in seen:
                out.append(c)
                seen.add(c)
    return out[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="+", required=True)
    ap.add_argument("--n", type=int, default=3500)
    a = ap.parse_args()
    from p3.write import Profile
    chars = common(a.n)
    for name in a.only:
        prof = Profile(f"preset_{name}", use_calib=False)
        for i in range(0, len(chars), 500):            # saved after every block
            prof.ensure(set(chars[i:i + 500]), variants=8)
        print(name, "library:", sum(1 for c in chars if prof.gen["cjk"].get(c)), "of", len(chars), flush=True)


if __name__ == "__main__":
    main()
