# 数值分析 作业 2

1. 用牛顿法求 $f(x) = x^2 - 2$ 的根，取 $x_0 = 1$，迭代两步。

解：迭代公式 $x_{k+1} = x_k - \dfrac{f(x_k)}{f'(x_k)} = \dfrac{x_k}{2} + \dfrac{1}{x_k}$。

| $k$ | $x_k$ | $\lvert x_k - \sqrt{2} \rvert$ |
|---|---|---|
| 0 | 1 | 0.4142 |
| 1 | 1.5 | 0.0858 |
| 2 | 1.4167 | 0.0025 |

2. 复化梯形公式及其误差：

$$
\int_a^b f(x)\,dx \approx \frac{h}{2}\left[f(x_0) + 2\sum_{k=1}^{n-1} f(x_k) + f(x_n)\right], \quad R = -\frac{b-a}{12}h^2 f''(\eta)
$$

3. 矩阵 $A$ 的条件数 $\operatorname{cond}(A) = \|A\|\,\|A^{-1}\|$，对 $A = \begin{pmatrix} 1 & 1 \\ 1 & 1.0001 \end{pmatrix}$，$\operatorname{cond}_\infty(A) \approx 4 \times 10^4$，方程组是病态的。
