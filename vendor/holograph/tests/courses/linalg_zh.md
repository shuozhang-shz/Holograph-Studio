# 线性代数 第五次作业

1. 求矩阵 $A = \begin{pmatrix} 2 & 1 \\ 1 & 2 \end{pmatrix}$ 的特征值和特征向量。

解：特征多项式为

$$
\det(A - \lambda E) = \begin{vmatrix} 2-\lambda & 1 \\ 1 & 2-\lambda \end{vmatrix} = (\lambda - 1)(\lambda - 3)
$$

所以 $\lambda_1 = 1$，$\lambda_2 = 3$。对 $\lambda_1 = 1$，解 $(A - E)x = 0$ 得 $\xi_1 = (1, -1)^T$；对 $\lambda_2 = 3$ 得 $\xi_2 = (1, 1)^T$。

2. 用初等行变换求解方程组。

$$
\left(\begin{array}{ccc|c} 1 & 2 & 1 & 4 \\ 2 & 5 & 3 & 9 \\ 1 & 3 & 3 & 7 \end{array}\right)
\to
\begin{pmatrix} 1 & 0 & 0 & 1 \\ 0 & 1 & 0 & 1 \\ 0 & 0 & 1 & 1 \end{pmatrix}
$$

所以 $x_1 = x_2 = x_3 = 1$。

3. 证明：若 $A^2 = A$，则 $A$ 的特征值只能是 $0$ 或 $1$。

证明：设 $A\xi = \lambda \xi$，$\xi \neq 0$，则

\begin{align*}
\lambda \xi &= A\xi = A^2 \xi \\
&= A(\lambda \xi) = \lambda^2 \xi ,
\end{align*}

于是 $(\lambda^2 - \lambda)\xi = 0$，又 $\xi \neq 0$，得 $\lambda \in \{0, 1\}$。 $\square$
