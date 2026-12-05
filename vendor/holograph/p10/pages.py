"""P10 check, part 3 (GPU): written lines of every preset as glyph lists (character, kind,
strokes in page px) for the page-level checks (p10.page_check): the B2 "same person"
discriminator between a page's Chinese and its digits, and legibility.

  python -m p10.pages        # -> data/p10/preset_pages.pkl
"""
import pickle

TEXTS = ["今天上课讲了函数的极限和连续，下课后要把例题再做一遍。",
         "第二题的答案是 3.5，我算错了一次，后来发现是符号写反了。",
         "实验测得的数据 12.8、13.4、15.0 和理论值相差不大。",
         "根据题意列出方程组，解得 x = 2，y = -1，代回检验成立。",
         "本周的作业一共 5 道题，第 4 题需要画图，2024 年 10 月 9 日交。",
         "注意积分的上下限 0 到 3，换元以后要跟着改变，结果是 27。",
         "Solution. The series converges because the ratio of consecutive terms tends to 1/2.",
         "The charge on the capacitor after 3 time constants is about 95 percent of the final value."]


def main():
    import p1.formula
    from p3.write import Profile
    p1.formula.ENGINE = "tex"
    src = pickle.load(open("data/p10/sources.pkl", "rb"))
    out = {}
    for name in src["groups"]:
        prof = Profile(f"preset_{name}")
        prof.ensure(set("".join(TEXTS)))
        gl = []
        for seed in range(3):
            page = prof.page(100 + seed, "blank")
            for t in TEXTS:
                page.line(t, 0.0)
            gl += [{"ch": g.get("ch"), "kind": g.get("kind"), "strokes": g["strokes"], "page": seed}
                   for g in page.glyphs if g.get("strokes")]
        out[name] = gl
        print(name, len(gl), "glyphs", flush=True)
    pickle.dump(out, open("data/p10/preset_pages.pkl", "wb"))


if __name__ == "__main__":
    main()
