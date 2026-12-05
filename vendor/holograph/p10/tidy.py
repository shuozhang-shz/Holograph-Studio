"""P10: make the neat presets tidy (user feedback: the "neat" preset was not neat).

A tidy preset (kit["preset"]["tidy"]):
  messy 0.5     the page irregularity (size, baseline, gaps, formula looseness) at half the
                source writers' level (p3.messy, multiplied with any --messy given)
  cjk_even 1    Chinese characters scaled to look equally big (p2.page.place)
  keep_p 0.95, variants 16   only the drafts the recogniser is surest of (Profile.ensure)
and its Chinese library is regenerated with those drafts.

  python -m p10.tidy --only neat upright neat_slim ... [--library]     # GPU:
"""
import argparse
import pickle

TIDY = {"messy": 0.5, "cjk_even": 1.0, "keep_p": 0.95, "variants": 16}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="+", required=True)
    ap.add_argument("--library", action="store_true")
    a = ap.parse_args()
    for n in a.only:
        f = f"data/p3/preset_{n}/kit.pkl"
        kit = pickle.load(open(f, "rb"))
        kit["preset"]["tidy"] = dict(TIDY)
        pickle.dump(kit, open(f, "wb"))
        print(n, "tidy", flush=True)
    if a.library:
        from p3.write import Profile
        from p10.library import common
        chars = common()
        for n in a.only:
            prof = Profile(f"preset_{n}", use_calib=False)
            for i in range(0, len(chars), 500):
                prof.ensure(set(chars[i:i + 500]), redo=True)
            print(n, "library:", sum(1 for c in chars if prof.gen["cjk"].get(c)), flush=True)


if __name__ == "__main__":
    main()
