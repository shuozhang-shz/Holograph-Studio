# Discrete Mathematics — Assignment 2

1. Prove that $\neg(p \wedge q) \equiv \neg p \vee \neg q$ using a truth table.

| $p$ | $q$ | $p \wedge q$ | $\neg(p \wedge q)$ | $\neg p \vee \neg q$ |
|---|---|---|---|---|
| T | T | T | F | F |
| T | F | F | T | T |
| F | T | F | T | T |
| F | F | F | T | T |

2. Let $A = \{1, 2, 3\}$ and $B = \{2, 3, 4\}$. Find $A \cup B$, $A \cap B$, $A \setminus B$ and $|A \times B|$.

Answer: $A \cup B = \{1, 2, 3, 4\}$, $A \cap B = \{2, 3\}$, $A \setminus B = \{1\}$, $|A \times B| = 9$.

3. Prove by induction that $\sum_{k=1}^{n} k^3 = \left(\frac{n(n+1)}{2}\right)^2$ for all $n \in \mathbb{N}$.

Proof. For $n = 1$ both sides equal $1$. Assume it holds for $n$. Then

$$
\sum_{k=1}^{n+1} k^3 = \frac{n^2(n+1)^2}{4} + (n+1)^3 = \frac{(n+1)^2 (n+2)^2}{4}.
$$

Hence $\forall n \geq 1$ the identity holds. $\square$
