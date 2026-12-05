"""P11 collection sheets: short (about 5 minutes) and long (about 15 minutes), in Chinese and in
English. One definition here feeds the web sheet (glyphsheet/index.html, the SHEETS block), the
printable PDFs (p11.paper) and the readers (p11.read -> p3.ingest).

Every item is one document "<part>-<index>" with its text and LaTeX label; parts:
  zh  Chinese characters in boxes      -> SDT style references
  dg  digits (each twice)              -> own digits
  en  lowercase letters                -> own letters
  up  uppercase letters                -> own letters
  gk  Greek letters                    -> own symbols (MathWriting labels, e.g. \\alpha)
  op  operators and brackets           -> own symbols
  fm  formula lines (written in a band) -> kept with the profile (sizes of scripts and fractions)
  ln  natural writing lines            -> page style, and more own glyphs from the aligned text
  ho  held-out lines                   -> never used for generation; only to check the result

The short sheets keep the P3 sheet's items, so a P3 export reads as short_zh.
"""

ZH15 = "永我的是你们国说道题解得数想写"
ZH_MORE = "设已知求证明因此所以由函积分矩"
LOWER15 = "abcdefgknprstxy"
LOWER = "abcdefghijklmnopqrstuvwxyz"
UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GREEK = [("α", "\\alpha"), ("β", "\\beta"), ("γ", "\\gamma"), ("δ", "\\delta"), ("ε", "\\epsilon"), ("η", "\\eta"),
         ("θ", "\\theta"), ("λ", "\\lambda"), ("μ", "\\mu"), ("ν", "\\nu"), ("ξ", "\\xi"), ("ρ", "\\rho"),
         ("σ", "\\sigma"), ("τ", "\\tau"), ("φ", "\\phi"), ("ψ", "\\psi"), ("ω", "\\omega"), ("Γ", "\\Gamma"),
         ("Δ", "\\Delta"), ("Θ", "\\Theta"), ("Λ", "\\Lambda"), ("Π", "\\Pi"), ("Φ", "\\Phi"), ("Ψ", "\\Psi"),
         ("Ω", "\\Omega")]
OPS_SHORT = [("+", "+"), ("−", "-"), ("×", "\\times"), ("÷", "\\div"), ("=", "="), ("(", "("), (")", ")"),
             ("/", "/"), (":", ":"), ("<", "<"), (">", ">"), ("π", "\\pi"), ("∫", "\\int"), ("Σ", "\\sum")]
OPS_MORE = [("≤", "\\le"), ("≥", "\\ge"), ("≠", "\\ne"), ("≈", "\\approx"), ("±", "\\pm"), ("∞", "\\infty"),
            ("∂", "\\partial"), ("∇", "\\nabla"), ("∏", "\\prod"), ("∈", "\\in"), ("⊂", "\\subset"), ("∪", "\\cup"),
            ("∩", "\\cap"), ("∅", "\\emptyset"), ("→", "\\rightarrow"), ("⇒", "\\Rightarrow"), ("∀", "\\forall"),
            ("∃", "\\exists"), ("[", "["), ("]", "]"), ("{", "\\{"), ("}", "\\}"), ("|", "|"), ("·", "\\cdot"),
            ("!", "!"), ("′", "\\prime"), ("≡", "\\equiv"), ("∼", "\\sim"), ("⊥", "\\perp"), ("∠", "\\angle"),
            ("%", "\\%")]
FORMULAS = ["∫₀¹ x² dx = 1/3", "P(A∪B) = P(A) + P(B) − P(AB)", "det(A − λE) = 0,  λ₁ = 2"]

LINES = {"zh": ["今天是2025年10月26日，气温在17到8度之间。", "第3题的答案是49，误差约为0.5%，见表2。"],
         "en": ["On October 26, 2025 it was between 8 and 17 degrees.",
                "The answer to problem 3 is 49, with an error of about 0.5%."]}
LINES_MORE = {"zh": ["由已知条件，当n=12时总和为156。", "答：这个矩阵的秩是3，行列式等于0。"],
              "en": ["Since n = 12, the sum of the first n terms is 156.",
                     "Hence the rank of the matrix is 3 and its determinant is 0."]}
HELD = {"zh": ["这次考试平均分是86分，比上次高了7分。", "设f(x)=ax+b，当x=2时y=7，求a和b。"],
        "en": ["The class average on this exam was 86, up by 7 points.",
               "Let f(x) = ax + b. If y = 7 when x = 2, find a and b."]}

# part names and guidance, per language
TXT = {
    "zh": {
        "zh": ("汉字", "每个字写一遍。程序用这些字学你的汉字写法，再写出其他字。"),
        "dg": ("数字", "每个写两遍，两遍不必一样。"),
        "en": ("小写字母", "每个写一遍。没写的字母由程序按你的风格补出来。"),
        "up": ("大写字母", "每个写一遍。"),
        "gk": ("希腊字母", "每个写一遍，照你平时在公式里的写法。"),
        "op": ("符号", "每个写一遍。根号和分数线由程序画，不用写。"),
        "fm": ("公式", "照平时写作业的样子写这一行公式，上下标、分数照常写。"),
        "ln": ("自然书写", "照平时的大小和速度连着写完一行。用来估计你的字大小、倾斜和字距，里面的数字也会用上。"),
        "ho": ("检验用", "写法同上。程序生成时看不到这两行，只用来检验像不像你。"),
    },
    "en": {
        "dg": ("Digits", "Write each digit twice; the two need not match."),
        "en": ("Lowercase letters", "Write each once, the way you usually do."),
        "up": ("Capital letters", "Write each once."),
        "gk": ("Greek letters", "Write each once, the way you write it in formulas."),
        "op": ("Symbols", "Write each once. Square roots and fraction bars are drawn by the program."),
        "fm": ("Formulas", "Write the formula as you would in homework, with scripts and fractions as usual."),
        "ln": ("Natural writing", "Write the line in one go at your usual size and speed. It sets the size, slant and spacing."),
        "ho": ("Check lines", "Same as above. The program never sees these two lines; they only check the result."),
    },
}

SHEETS = {}


def _part(lang, pid, need, kind, items, math):
    name, about = TXT[lang][pid]
    return {"id": pid, "name": name, "about": about, "need": need, "kind": kind, "math": math,
            "items": [list(x) for x in items]}


def _define():
    for lang in ("zh", "en"):
        for size in ("short", "long"):
            P = []
            if lang == "zh":
                P.append(_part(lang, "zh", 1, "box", [(c, c) for c in ZH15 + (ZH_MORE if size == "long" else "")], False))
            P.append(_part(lang, "dg", 2, "box", [(c, c) for c in "0123456789"], True))
            lower = LOWER if (size == "long" or lang == "en") else LOWER15
            P.append(_part(lang, "en", 1, "box", [(c, c) for c in lower], True))
            if size == "long":
                P.append(_part(lang, "up", 1, "box", [(c, c) for c in UPPER], True))
                P.append(_part(lang, "gk", 1, "box", GREEK, True))
            P.append(_part(lang, "op", 1, "box", OPS_SHORT + (OPS_MORE if size == "long" else []), True))
            if size == "long":
                P.append(_part(lang, "fm", 1, "line", [(t, None) for t in FORMULAS], True))
            P.append(_part(lang, "ln", 1, "line", [(t, None) for t in LINES[lang] + (LINES_MORE[lang] if size == "long" else [])], False))
            if size == "long":
                P.append(_part(lang, "ho", 1, "line", [(t, None) for t in HELD[lang]], False))
            SHEETS[f"{size}_{lang}"] = {"id": f"{size}_{lang}", "lang": lang, "size": size, "parts": P}


GREEK_COMMON = [g for g in GREEK if g[0] in "αβγδεθλμσφωΔΩ"] + [("π", "\\pi"), ("Σ", "\\sum")]
OPS_SUPP = [("+", "+"), ("−", "-"), ("×", "\\times"), ("÷", "\\div"), ("=", "="), ("<", "<"), (">", ">"),
            ("≤", "\\le"), ("≥", "\\ge"), ("≠", "\\ne"), ("≈", "\\approx"), ("±", "\\pm"), ("∞", "\\infty"),
            ("∫", "\\int"), ("∏", "\\prod"), ("∂", "\\partial"), ("∇", "\\nabla"), ("(", "("), (")", ")"),
            ("[", "["), ("]", "]"), ("{", "\\{"), ("}", "\\}"), ("|", "|"), ("/", "/"), ("!", "!"),
            ("∈", "\\in"), ("→", "\\rightarrow"), ("·", "\\cdot"), ("′", "\\prime")]
TXT["zh"]["dg1"] = ("数字", "每个写一遍。")
TXT["en"]["dg1"] = ("Digits", "Write each once.")


def _define_supp():
    """P11 (2026-11-27): the supplement sheet. Chinese comes from a person's handwritten homework
    (a few hundred characters are needed to look like them); the sheet adds what homework rarely
    has: every letter, Greek, symbols, a few formula lines. Whatever is written is used."""
    for lang in ("zh", "en"):
        dg = _part(lang, "dg1", 1, "box", [(c, c) for c in "0123456789"], True)
        dg["id"] = "dg"
        P = [dg,
             _part(lang, "en", 1, "box", [(c, c) for c in LOWER], True),
             _part(lang, "up", 1, "box", [(c, c) for c in UPPER], True),
             _part(lang, "gk", 1, "box", GREEK_COMMON, True),
             _part(lang, "op", 1, "box", OPS_SUPP, True),
             _part(lang, "fm", 1, "line", [(t, None) for t in FORMULAS], True)]
        SHEETS[f"supp_{lang}"] = {"id": f"supp_{lang}", "lang": lang, "size": "supp", "parts": P}


_define()
_define_supp()
ORDER = ["short_zh", "long_zh", "short_en", "long_en"]          # page code: index in this list
ORDER2 = ["supp_zh", "supp_en"]                                  # page code with the 7th square: index here

TITLE = {"supp_zh": "holograph 字迹补充表", "supp_en": "holograph handwriting supplement",
         "short_zh": "holograph 字迹收集单（短表）", "long_zh": "holograph 字迹收集单（长表）",
         "short_en": "holograph handwriting sheet (short)", "long_en": "holograph handwriting sheet (long)"}
MINUTES = {"short": 5, "long": 15, "supp": 8}
PRIVACY = {"zh": "你写的字只用来生成你自己的手写页面，不用于训练模型，也不用于评测；你可以随时要求删除。",
           "en": "What you write is used only to make your own handwritten pages: never to train models or for "
                 "evaluation, and it is deleted whenever you ask."}


def items(sheet):
    """[(key, part, need, kind, text, latex)] in page order (the p3.sheet.items format)."""
    out = []
    for p in SHEETS[sheet]["parts"]:
        for i, (text, latex) in enumerate(p["items"]):
            out.append((f"{p['id']}-{i}", p["id"], p["need"], p["kind"], text, latex))
    return out


def count(sheet):
    return sum(p["need"] * len(p["items"]) for p in SHEETS[sheet]["parts"])


if __name__ == "__main__":
    for s in ORDER + ORDER2:
        print(s, count(s), "writings;", " ".join(f"{p['id']}:{len(p['items'])}x{p['need']}" for p in SHEETS[s]["parts"]))
