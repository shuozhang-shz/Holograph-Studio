# Calculus I — Homework 4 (with figures)

1. Sketch $y = x^2$ and $y = 2x$ and find the area between them.

```tikz
\begin{tikzpicture}
\begin{axis}[axis lines=middle, xlabel=$x$, ylabel=$y$, xmin=-0.5, xmax=2.6, ymin=-0.5, ymax=5, width=7cm, height=6cm, xtick={1,2}, ytick={2,4}]
  \addplot[domain=-0.3:2.2, samples=40] {x^2} node[pos=0.95, right] {$y=x^2$};
  \addplot[domain=-0.2:2.3, samples=2] {2*x} node[pos=0.9, left] {$y=2x$};
\end{axis}
\end{tikzpicture}
```

The curves meet at $x = 0$ and $x = 2$, so $A = \int_0^2 (2x - x^2)\,dx = \frac{4}{3}$.

2. In triangle $ABC$ the angle at $C$ is a right angle.

```tikz
\begin{tikzpicture}[scale=1.3]
  \coordinate (A) at (0,0); \coordinate (B) at (4,0); \coordinate (C) at (4,3);
  \draw (A) -- (B) -- (C) -- cycle;
  \draw (3.7,0) -- (3.7,0.3) -- (4,0.3);
  \node[below left] at (A) {$A$}; \node[below right] at (B) {$B$}; \node[above] at (C) {$C$};
  \node[below] at (2,0) {$4$}; \node[right] at (4,1.5) {$3$}; \node[above left] at (2,1.5) {$5$};
\end{tikzpicture}
```

3. A binary search tree after inserting $5, 3, 8, 1, 4$:

```tikz
\begin{tikzpicture}[every node/.style={circle, draw, minimum size=6mm}, level distance=11mm, level 1/.style={sibling distance=24mm}, level 2/.style={sibling distance=12mm}]
  \node {5} child {node {3} child {node {1}} child {node {4}}} child {node {8}};
\end{tikzpicture}
```

4. The diagram commutes:

```tikz
\begin{tikzcd}
A \arrow[r, "f"] \arrow[d, "g"'] & B \arrow[d, "h"] \\
C \arrow[r, "k"'] & D
\end{tikzcd}
```

![Photo of my lab setup](setup.png)
