"""Content of the early P1 demo answer sheet: one probability solution with tables, used by the first
research scripts as a page to write and as a character set. (Written for this project; it replaced the
earlier sheet's text before the code was published.)

Blocks:
  ("line", text, indent_em)   indent in em, text as written by hand
  ("table", rows, col_w_em)   rows of cell strings, column widths in em
  ("gap", em)
"""
E = 1.0

BLOCKS = [
    ("line", "A32", 0.0),
    ("line", "解：袋中有 2 个红球、3 个白球，不放回地取两次，设 X 为取到红球的个数，", 0.0),
    ("line", "Y 为第一次取到红球时的值 1，否则为 0，则 (X,Y) 的联合分布律为", 1.55),
    ("table", [["X\\Y", "0", "1"],
               ["0", "0.30", "0"],
               ["1", "0.30", "0.30"],
               ["2", "0", "0.10"]], [2.3, 2.75, 2.75], 1.5),
    ("gap", 0.3),
    ("line", "(1) X 的可能取值为 0,1,2，且", 0.0),
    ("line", "P{X=0}=3/5×2/4=0.30", 1.7),
    ("line", "P{X=1}=2/5×3/4+3/5×2/4=0.60", 1.7),
    ("line", "P{X=2}=2/5×1/4=0.10，故 X 的分布律为", 1.7),
    ("table", [["X", "0", "1", "2"],
               ["p", "0.30", "0.60", "0.10"]], [2.1] + [2.7] * 3, 1.2),
    ("gap", 0.28),
    ("line", "(2) E(X)=0×0.30+1×0.60+2×0.10=0.80，", 0.0),
    ("line", "E(X^2)=1×0.60+4×0.10=1.00，", 1.7),
    ("line", "D(X)=E(X^2)-[E(X)]^2=1.00-0.64=0.36。", 1.7),
    ("gap", 0.28),
    ("line", "(3) P{Y=1|X=1}=P{X=1,Y=1}/P{X=1}=0.30/0.60=0.50，", 0.0),
    ("line", "故已知恰好取到一个红球时，它在第一次取到的概率为 1/2。", 1.7),
]


def characters():
    chars = set()
    for b in BLOCKS:
        if b[0] == "line":
            chars |= set(b[1])
        elif b[0] == "table":
            for row in b[1]:
                for cell in row:
                    chars |= set(cell)
    chars.discard(" ")
    return chars
