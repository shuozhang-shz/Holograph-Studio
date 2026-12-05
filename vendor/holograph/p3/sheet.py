"""The P3 glyph sheet (glyphsheet/index.html), mirrored here so the importer and the simulator agree
with the page. Keep the two in sync: the page's PARTS defines document keys "<part>-<index>"."""

ZH = "永我的是你们国说道题解得数想写"
DIGITS = "0123456789"
LETTERS = "abcdefgknprstxy"
OPS = [("+", "+"), ("−", "-"), ("×", "\\times"), ("=", "="), ("(", "("), (")", ")"), ("/", "/"),
       ("%", "\\%"), (":", ":"), ("π", "\\pi"), ("∫", "\\int"), ("Σ", "\\sum")]
KIT_LINES = ["今天是2025年10月26日，气温在17到8度之间。", "第3题的答案是49，误差约为0.5%，见表2。"]
HELD_LINES = ["这次考试平均分是86分，比上次高了7分。", "设f(x)=ax+b，当x=2时y=7，求a和b。"]

PARTS = [("zh", 1, "box", [(c, c) for c in ZH]),
         ("dg", 2, "box", [(c, c) for c in DIGITS]),
         ("en", 1, "box", [(c, c) for c in LETTERS]),
         ("op", 1, "box", OPS),
         ("ln", 1, "line", [(t, None) for t in KIT_LINES]),
         ("ho", 1, "line", [(t, None) for t in HELD_LINES])]

# what the page writes for "−" in running text is the ASCII hyphen
TEXT_CHAR = {"−": "-"}


def items():
    """[(key, part, need, kind, text, latex)] in page order."""
    out = []
    for part, need, kind, its in PARTS:
        for i, (text, latex) in enumerate(its):
            out.append((f"{part}-{i}", part, need, kind, text, latex))
    return out
