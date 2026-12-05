"""P7: the symbols of university coursework, by area. Each entry is a small formula that shows the
symbol the way it is used (accents on a letter, operators with limits ...). Written from the
standard LaTeX symbol lists (amsmath / amssymb / mathtools / physics / mhchem / siunitx) and the
notation of the 20 course areas of tests/courses; not collected from anyone.
"""

GREEK_LOWER = ("alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi "
               "varpi rho varrho sigma varsigma tau upsilon phi varphi chi psi omega").split()
GREEK_UPPER = "Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega".split()

AREAS = {
    "letters": [chr(c) for c in range(ord("a"), ord("z") + 1)] + [chr(c) for c in range(ord("A"), ord("Z") + 1)]
               + [str(d) for d in range(10)],
    "greek": ["\\" + g for g in GREEK_LOWER + GREEK_UPPER],
    "fonts": [f"\\mathbb{{{c}}}" for c in "NZQRCFPEKH"] + [f"\\mathcal{{{c}}}" for c in "ABCDEFGHLMNOPRSTX"]
             + [f"\\mathscr{{{c}}}" for c in "FLH"] + [f"\\mathfrak{{{c}}}" for c in "gS"]
             + ["\\mathbf{v}", "\\mathbf{F}", "\\boldsymbol{\\sigma}", "\\vec{v}", "\\ell", "\\hbar", "\\Re z", "\\Im z",
                "\\aleph_0", "\\imath", "\\jmath"],
    "arith": ["a + b", "a - b", "a \\pm b", "a \\mp b", "a \\times b", "a \\cdot b", "a \\div b", "a / b", "a * b",
              "a \\ast b", "a \\star b", "a \\circ b", "a \\bullet b", "n!", "a \\% ", "30^\\circ", "x'", "x''", "x'''",
              "|x|", "\\|x\\|", "\\lfloor x \\rfloor", "\\lceil x \\rceil", "\\langle x, y \\rangle", "\\{a\\}", "[a, b)"],
    "relations": ["a = b", "a \\ne b", "a < b", "a > b", "a \\le b", "a \\ge b", "a \\leqslant b", "a \\geqslant b",
                  "a \\ll b", "a \\gg b", "a \\approx b", "a \\sim b", "a \\simeq b", "a \\cong b", "a \\equiv b",
                  "a \\propto b", "a \\doteq b", "a \\triangleq b", "a := b", "a \\coloneqq b", "a \\stackrel{\\text{def}}{=} b",
                  "a \\prec b", "a \\succ b", "a \\preceq b", "a \\parallel b", "a \\perp b", "a \\mid b", "a \\nmid b",
                  "a \\asymp b", "a \\lesssim b", "a \\gtrsim b"],
    "logic_sets": ["\\forall x", "\\exists x", "\\nexists x", "\\neg p", "p \\wedge q", "p \\vee q", "p \\oplus q",
                   "p \\Rightarrow q", "p \\Leftarrow q", "p \\Leftrightarrow q", "p \\implies q", "p \\iff q",
                   "p \\to q", "\\top", "\\bot", "\\vdash p", "\\models p", "\\therefore", "\\because",
                   "x \\in A", "x \\notin A", "A \\ni x", "A \\subset B", "A \\subseteq B", "A \\subsetneq B",
                   "A \\supset B", "A \\supseteq B", "A \\cup B", "A \\cap B", "A \\setminus B", "\\overline{A}",
                   "A^c", "\\emptyset", "\\varnothing", "A \\times B", "\\bigcup_{i=1}^n A_i", "\\bigcap_{i} A_i",
                   "\\{x \\mid x > 0\\}", "\\mathcal{P}(A)", "|A|"],
    "calculus": ["\\infty", "\\lim_{x \\to 0}", "\\limsup_{n}", "\\sum_{i=1}^{n}", "\\prod_{k=1}^{n}",
                 "\\int_a^b f\\,dx", "\\iint_D", "\\iiint_V", "\\oint_C", "\\oiint_S", "\\partial f", "\\nabla f",
                 "\\nabla \\cdot \\vec{E}", "\\nabla \\times \\vec{B}", "\\nabla^2 u", "\\Delta x", "\\dot{x}",
                 "\\ddot{x}", "f'(x)", "\\frac{dy}{dx}", "\\frac{\\partial^2 u}{\\partial x^2}", "\\dv{f}{x}",
                 "\\pdv{f}{x}", "\\sqrt{x}", "\\sqrt[3]{x}", "e^{i\\pi}", "\\ln x", "\\log_2 n", "\\exp x",
                 "\\sin x", "\\cos x", "\\tan x", "\\cot x", "\\sec x", "\\csc x", "\\arcsin x", "\\arctan x",
                 "\\sinh x", "\\cosh x", "\\tanh x", "\\max f", "\\min f", "\\sup A", "\\inf A", "\\arg z",
                 "\\deg p", "\\operatorname{sgn} x", "\\mathrm{d}x", "x \\mapsto x^2", "f: A \\to B",
                 "f \\circ g", "f^{-1}", "\\int_0^{\\infty} e^{-x}\\,dx", "\\left. f \\right|_{0}^{1}", "\\cdots",
                 "\\ldots", "\\vdots", "\\ddots", "o(x)", "O(n)", "\\Theta(n)", "\\binom{n}{k}"],
    "linalg": ["A^T", "A^{-1}", "A^\\dagger", "A^*", "\\det A", "\\operatorname{tr} A", "\\operatorname{rank} A",
               "\\dim V", "\\ker T", "\\operatorname{span}", "\\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}",
               "\\begin{bmatrix} a \\\\ b \\end{bmatrix}", "\\begin{vmatrix} a & b \\\\ c & d \\end{vmatrix}",
               "\\begin{Vmatrix} a \\end{Vmatrix}", "\\begin{pmatrix} 1 & \\cdots & 0 \\\\ \\vdots & \\ddots & \\vdots \\\\ 0 & \\cdots & 1 \\end{pmatrix}",
               "\\left(\\begin{array}{cc|c} 1 & 2 & 3 \\\\ 4 & 5 & 6 \\end{array}\\right)", "u \\otimes v",
               "U \\oplus W", "\\hat{x}", "\\tilde{x}", "\\bar{x}", "\\vec{a}", "\\overrightarrow{AB}",
               "\\widehat{xy}", "\\widetilde{xy}", "\\overline{AB}", "\\underline{x}", "\\|v\\|_2",
               "\\langle u | v \\rangle", "\\mathbf{0}", "\\overbrace{a+b}^{n}", "\\underbrace{a+b}_{n}"],
    "probability": ["P(A \\mid B)", "\\mathbb{E}[X]", "\\operatorname{Var}(X)", "\\operatorname{Cov}(X, Y)",
                    "X \\sim N(\\mu, \\sigma^2)", "\\bar{X}", "\\hat{\\theta}", "\\chi^2", "\\Phi(x)",
                    "X \\perp Y", "\\xrightarrow{d}", "\\xrightarrow{P}", "\\stackrel{iid}{\\sim}", "H_0: \\mu = 0"],
    "physics": ["\\hbar", "\\bra{\\psi}", "\\ket{\\psi}", "\\braket{\\phi|\\psi}", "\\hat{H}", "[\\hat{x}, \\hat{p}]",
                "\\vec{F} = m\\vec{a}", "\\varepsilon_0", "\\mu_0", "\\Omega", "30^\\circ", "\\SI{9.8}{m/s^2}",
                "\\SI{5}{\\micro\\farad}", "\\SI{2}{\\kilo\\ohm}", "\\SI{25}{\\celsius}", "\\SI{1.5}{\\angstrom}", "\\lambda",
                "\\psi^*", "\\sigma_x", "\\langle x \\rangle", "\\Delta x \\Delta p \\ge \\frac{\\hbar}{2}",
                "\\oint \\vec{E}\\cdot d\\vec{A}", "\\propto", "\\approx", "\\odot", "\\otimes"],
    "chemistry": ["\\ce{H2O}", "\\ce{SO4^2-}", "\\ce{A -> B}", "\\ce{A <=> B}", "\\ce{A <- B}", "\\ce{A <-> B}",
                  "\\ce{Cl2 ^}", "\\ce{BaSO4 v}", "\\ce{->[\\Delta]}", "\\ce{->[catalyst]}", "\\ce{Fe^{3+}}",
                  "\\ce{^{14}_{6}C}", "\\ce{CuSO4.5H2O}", "\\Delta_r H_m^\\ominus", "\\mathrm{pH}", "K_a",
                  "\\ce{[Cu(NH3)4]^2+}", "\\ce{A + B ->[H+] C}"],
    "engineering": ["j\\omega", "Z = R + jX", "10\\angle 30^\\circ", "\\dot{U}", "\\dot{I}", "\\mathcal{L}\\{f\\}",
                    "\\mathcal{F}\\{f\\}", "\\mathcal{Z}\\{x[n]\\}", "x[n] * h[n]", "\\delta(t)", "u(t)", "H(s)",
                    "|H(j\\omega)|", "\\angle H", "\\omega_n", "\\zeta", "\\tau", "\\Re\\{s\\}", "e^{-j\\omega t}",
                    "\\overline{A + B}", "A \\oplus B", "\\bar{A}\\cdot B", "\\uparrow", "\\downarrow"],
    "cs": ["O(n \\log n)", "\\Omega(n)", "\\lfloor n/2 \\rfloor", "a \\bmod n", "a \\equiv b \\pmod{n}",
           "\\gcd(a, b)", "\\operatorname{lcm}", "\\sum_{i=0}^{n-1}", "T(n) = 2T(n/2) + n", "\\{0, 1\\}^*",
           "\\Sigma^*", "\\epsilon", "\\langle G \\rangle", "\\vdash", "\\leftarrow", "x \\gets 0", "\\neq",
           "\\land", "\\lor", "\\lnot", "\\oplus", "\\#", "\\&", "\\_"],
    "economics": ["\\frac{\\partial U}{\\partial x}", "MR = MC", "\\max_{x} U(x)", "\\text{s.t.}", "\\lambda^*",
                  "\\%\\Delta Q", "\\varepsilon", "\\pi^*", "\\$100", "\\beta^t", "\\sum_{t=0}^{\\infty} \\beta^t u(c_t)"],
}


def checklist():
    out = []
    for area, items in AREAS.items():
        out += [(area, s) for s in items]
    return out
