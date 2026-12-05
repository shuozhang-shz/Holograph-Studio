# 概率论与数理统计 作业 4

1. 设 $X \sim N(\mu, \sigma^2)$，求 $P(|X - \mu| < 2\sigma)$。

解：令 $Z = \dfrac{X - \mu}{\sigma} \sim N(0, 1)$，则

$$
P(|X - \mu| < 2\sigma) = P(|Z| < 2) = 2\Phi(2) - 1 \approx 0.9545
$$

2. 设随机变量 $X$ 的概率密度为

$$
f(x) = \begin{cases} 2x, & 0 < x < 1, \\ 0, & \text{其他}. \end{cases}
$$

求 $E(X)$ 和 $D(X)$。

解：

\begin{align*}
E(X) &= \int_{0}^{1} x \cdot 2x \, dx = \frac{2}{3}, \\
E(X^2) &= \int_{0}^{1} x^2 \cdot 2x \, dx = \frac{1}{2}, \\
D(X) &= E(X^2) - [E(X)]^2 = \frac{1}{2} - \frac{4}{9} = \frac{1}{18}.
\end{align*}

3. 样本均值 $\bar{X} = \frac{1}{n}\sum_{i=1}^{n} X_i$，证明 $E(\bar{X}) = \mu$，$D(\bar{X}) = \dfrac{\sigma^2}{n}$。

| $x$ | 0 | 1 | 2 |
|---|---|---|---|
| $P(X = x)$ | 0.25 | 0.5 | 0.25 |
