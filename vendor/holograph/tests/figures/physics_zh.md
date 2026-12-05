# 大学物理 作业 7（带图）

1. 质量为 $m$ 的物块静止在倾角为 $\theta$ 的斜面上，画出受力图并求摩擦力。

```tikz
\begin{tikzpicture}[scale=1.2]
  \draw (0,0) -- (4,0) -- (4,2.3) -- cycle;
  \draw (0.8,0) arc (0:30:0.8) node[midway,right] {$\theta$};
  \begin{scope}[shift={(2.2,1.27)}, rotate=30]
    \draw (-0.4,0) rectangle (0.4,0.6);
    \draw[->, thick] (0,0.3) -- (0,1.5) node[above] {$N$};
    \draw[->, thick] (0,0.3) -- (-1.2,0.3) node[left] {$f$};
  \end{scope}
  \draw[->, thick] (2.05,1.53) -- (2.05,0.2) node[below] {$mg$};
\end{tikzpicture}
```

解：沿斜面方向受力平衡，$f = mg\sin\theta$；垂直斜面方向 $N = mg\cos\theta$。

2. 如图电路，求电容充电时间常数。

```circuitikz
\begin{circuitikz}
  \draw (0,0) to[battery1, l=$\varepsilon$] (0,2.5)
        to[R, l=$R$] (3,2.5)
        to[C, l=$C$] (3,0) -- (0,0);
\end{circuitikz}
```

解：$\tau = RC$。
