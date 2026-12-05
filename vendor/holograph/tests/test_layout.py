"""Layout rules of the writer that need no data: where long formulas break, what may not start a line,
and how a fraction's numerator and denominator are kept under its bar."""
import numpy as np

from p1.formula import fit_fractions
from p3.write import split_rel, split_sep, tokens


def test_statements_break_at_quads_not_inside():
    tok = r"$\dot{q}_i = \frac{\partial H}{\partial p_i}, \qquad \dot{p}_i = -\frac{\partial H}{\partial q_i}, \qquad i = 1, 2, \dots, s .$"
    parts = split_rel(tok)
    assert [p.strip() for p in parts] == [r"$\dot{q}_i = \frac{\partial H}{\partial p_i},$",
                                          r"$\dot{p}_i = -\frac{\partial H}{\partial q_i},$",
                                          r"$i = 1, 2, \dots, s .$"]
    assert parts[0].endswith(" " * 5)              # a \qquad becomes written space


def test_an_implication_starts_the_next_piece():
    parts = split_sep(r"a = 0 \quad \Rightarrow \quad b = 0")
    assert [p for p, _ in parts] == ["a = 0", r"\Rightarrow \quad b = 0"]


def test_nothing_is_cut_inside_braces_or_environments():
    assert split_sep(r"f(x) = \begin{cases} 1 \quad x>0 \\ 0 \end{cases}") is None
    assert split_rel(r"$P(|Z| < 2)$") == [r"$P(|Z| < 2)$"]


def test_later_relations_break_when_there_is_no_separator():
    assert split_rel("$a = b = c$, ") == ["$a = b$ ", "$= c$, "]


def test_end_of_proof_square_stays_with_the_last_word():
    assert tokens(r"即得。$\square$")[-1] == r"得。$\square$"
    assert tokens(r"得 $\lambda \in \{0, 1\}$。 $\square$")[-1] == r"$\lambda \in \{0, 1\}$。 $\square$"
    assert tokens("holds. $\\square$")[-1] == "holds. $\\square$"


def test_closing_punctuation_never_starts_a_line():
    assert tokens("解：令")[:2] == ["解：", "令"]


def test_a_too_wide_denominator_is_drawn_under_its_bar():
    rules = [(0.0, -1.0, 100.0, 1.0)]
    den = [np.array([[-10.0, 20.0], [110.0, 20.0]])]          # 120 wide under a 100 bar (squeezed by at most 0.7)
    out = list(den)
    fit_fractions(out, [((0, 1), 0)], rules, em=60.0)
    x = out[0][:, 0]
    assert x.min() >= 0.0 - 1e-6 and x.max() <= 100.0 + 1e-6
    assert x.max() - x.min() <= 0.96 * 100 + 1e-6
