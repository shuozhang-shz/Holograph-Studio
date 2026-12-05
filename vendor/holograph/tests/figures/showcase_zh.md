# 综合作业（大图）

1. 倾角为 $\theta$ 的斜面顶端装一个定滑轮，$m_1$ 在斜面上，用轻绳跨过滑轮与悬挂的 $m_2$ 相连，$m_1$ 沿斜面向上运动。画出两物体的受力图。

```tikz
\begin{tikzpicture}[scale=1.35, >=Stealth]
  \draw (0,0) -- (5,0) -- (5,2.887) -- cycle;
  \foreach \x in {0.3,0.6,...,4.8} \draw (\x,0) -- (\x-0.2,-0.2);
  \draw (0.9,0) arc (0:30:0.9);
  \node at (1.2,0.27) {$\theta$};
  \draw (5,2.887) circle (0.35);
  \fill (5,2.887) circle (1.3pt);
  \draw (5,2.887) -- (5.25,3.5) -- (4.75,3.5) -- cycle;
  \begin{scope}[rotate=30]
    \draw (2.3,0) rectangle (3.5,0.7);
    \node at (2.58,0.36) {$m_1$};
    \draw (3.5,0.35) -- (5.774,0.35);
    \draw[->, very thick] (2.9,0.7) -- (2.9,1.9) node[above] {$N$};
    \draw[->, very thick] (3.5,0.35) -- (4.6,0.35) node[above left] {$T$};
    \draw[->, very thick] (2.3,0.12) -- (1.2,0.12) node[above left] {$f$};
  \end{scope}
  \draw[->, very thick] (2.336,1.753) -- (2.336,0.55) node[below] {$m_1 g$};
  \draw (5.35,2.887) -- (5.35,1.5);
  \draw (5.08,0.85) rectangle (5.62,1.5);
  \node at (5.35,1.18) {$m_2$};
  \draw[->, very thick] (5.35,1.5) -- (5.35,2.25) node[right] {$T$};
  \draw[->, very thick] (5.35,0.85) -- (5.35,0.2) node[below] {$m_2 g$};
\end{tikzpicture}
```

2. 分压式偏置的共射极放大电路，画出直流通路和微变等效电路。

```circuitikz
\begin{circuitikz}
  \draw (4,0) node[npn](Q){};
  \draw (1.2,3.6) -- (9.2,3.6) to[short, -o] (9.8,3.6) node[right] {$+V_{CC}$};
  \draw (-1.2,-3.6) -- (9.2,-3.6);
  \draw (2.5,3.6) node[circ]{} to[R, l=$R_{B1}$] (2.5,0) node[circ]{} to[R, l=$R_{B2}$] (2.5,-3.6) node[circ]{};
  \draw (2.5,0) -- (Q.base);
  \draw (4,3.6) node[circ]{} to[R, l_=$R_C$] (4,1.5) node[circ]{} -- (Q.collector);
  \draw (Q.emitter) -- (4,-1.3) node[circ]{} to[R, l_=$R_E$] (4,-3.6) node[circ]{};
  \draw (4,-1.3) -- (5.6,-1.3) to[C, l=$C_E$] (5.6,-3.6) node[circ]{};
  \draw (4,1.5) to[C, l=$C_2$] (7.2,1.5) node[circ]{} to[R, l=$R_L$] (7.2,-3.6) node[circ]{};
  \draw (7.2,1.5) to[short, -o] (8.6,1.5) node[right] {$u_o$};
  \draw (2.5,0) to[C, l_=$C_1$] (0.8,0) to[R, l_=$R_s$] (-1.2,0) to[sV, l_=$u_s$] (-1.2,-3.6);
  \draw (4,-3.6) node[ground]{};
\end{circuitikz}
```

3. 三运放仪表放大器，求 $u_o$ 与 $u_{i1}-u_{i2}$ 的关系。

```circuitikz
\begin{circuitikz}
  \draw (0,3) node[op amp, noinv input up](A1){$A_1$};
  \draw (0,-3) node[op amp](A2){$A_2$};
  \draw (6.5,0) node[op amp](A3){$A_3$};
  \draw (A1.+) to[short, -o] ++(-2.6,0) node[left] {$u_{i1}$};
  \draw (A2.+) to[short, -o] ++(-2.6,0) node[left] {$u_{i2}$};
  \draw (A1.-) -- ++(-0.5,0) coordinate(j1) -- ++(-0.9,0) coordinate(m1);
  \draw (A2.-) -- ++(-0.5,0) coordinate(j2) -- ++(-0.9,0) coordinate(m2);
  \draw (m1) node[circ]{} to[R, l_=$R_G$] (m2) node[circ]{};
  \draw (j1) node[circ]{} -- ++(0,-1.3) coordinate(f1) to[R, l_=$R_2$] (f1 -| A1.out) -- (A1.out);
  \draw (j2) node[circ]{} -- ++(0,1.3) coordinate(f2) to[R, l=$R_2$] (f2 -| A2.out) -- (A2.out);
  \draw (A1.out) node[circ]{} -- ++(0.7,0) coordinate(o1) -- (o1 |- A3.-) to[R, l=$R_3$] ++(2.4,0) coordinate(k) -- (A3.-);
  \draw (A2.out) node[circ]{} -- ++(0.7,0) coordinate(o2) -- (o2 |- A3.+) to[R, l_=$R_3$] ++(2.4,0) coordinate(p) -- (A3.+);
  \draw (k) node[circ]{} -- ++(0,1.4) coordinate(f3) to[R, l=$R_4$] (f3 -| A3.out) -- (A3.out);
  \draw (p) node[circ]{} to[R, l_=$R_4$] ++(0,-1.8) node[ground]{};
  \draw (A3.out) node[circ]{} to[short, -o] ++(1,0) node[right] {$u_o$};
\end{circuitikz}
```

4. 画出马鞍面 $z = x^2 - y^2$，说明原点是驻点但不是极值点。

```tikz
\begin{tikzpicture}
\begin{axis}[view={55}{28}, width=10cm, height=9cm, xlabel=$x$, ylabel=$y$, zlabel=$z$, title={$z=x^2-y^2$},
             xtick={-2,0,2}, ytick={0,2}, ztick={-4,0,4}]
  \addplot3[mesh, black, samples=15, domain=-2:2, y domain=-2:2] {x^2 - y^2};
\end{axis}
\end{tikzpicture}
```

5. 用 Dijkstra 算法求 $s$ 到其余各点的最短路。

```tikz
\begin{tikzpicture}[>=Stealth, scale=1.25, vertex/.style={circle, draw, minimum size=9mm}]
  \node[vertex] (s) at (0,0) {$s$};
  \node[vertex] (a) at (2.6,1.8) {$a$};
  \node[vertex] (b) at (2.6,-1.8) {$b$};
  \node[vertex] (c) at (5.4,1.8) {$c$};
  \node[vertex] (d) at (5.4,-1.8) {$d$};
  \node[vertex] (t) at (8,0) {$t$};
  \begin{scope}[every node/.style={fill=white, inner sep=1.5pt}]
    \draw[->] (s) -- node {4} (a);
    \draw[->] (s) -- node {2} (b);
    \draw[->] (b) -- node {1} (a);
    \draw[->] (a) -- node {5} (c);
    \draw[->] (b) -- node {8} (d);
    \draw[->] (b) -- node[pos=0.3] {10} (c);
    \draw[->] (c) -- node {2} (d);
    \draw[->] (c) -- node {6} (t);
    \draw[->] (d) -- node {3} (t);
    \draw[->] (a) to[bend left=50] node {9} (t);
  \end{scope}
\end{tikzpicture}
```

6. 蛇引理：由下图的交换图得到正合列。

```tikz
\begin{tikzcd}[column sep=large, row sep=large]
 & \ker f \arrow[r] \arrow[d] & \ker g \arrow[r] \arrow[d] & \ker h \arrow[d]
   \arrow[dddll, rounded corners, to path={ -- ([xshift=3ex]\tikztostart.east) |- ($(B.south)!0.5!(Bp.north)$) \tikztonodes -| ([xshift=-3ex]\tikztotarget.west) -- (\tikztotarget)}, "\partial" near start] \\
 & A \arrow[r] \arrow[d, "f"] & |[alias=B]| B \arrow[r] \arrow[d, "g"] & C \arrow[r] \arrow[d, "h"] & 0 \\
 0 \arrow[r] & A' \arrow[r] \arrow[d] & |[alias=Bp]| B' \arrow[r] \arrow[d] & C' \arrow[d] \\
 & \operatorname{coker} f \arrow[r] & \operatorname{coker} g \arrow[r] & \operatorname{coker} h
\end{tikzcd}
```

7. 乙酸和乙醇在浓硫酸催化下加热的反应。

```chemfig
\schemestart
\chemfig{CH_3-C(=[1]O)-[7]OH}
\+
\chemfig{HO-CH_2-CH_3}
\arrow{<=>[浓硫酸][$\Delta$]}[,1.6]
\chemfig{CH_3-C(=[1]O)-[7]O-CH_2-CH_3}
\+
\chemfig{H_2O}
\schemestop
```
