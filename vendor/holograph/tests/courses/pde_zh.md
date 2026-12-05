# 数学物理方程 作业 4

1. 用分离变量法求解

$$
\begin{cases}
u_t = a^2 u_{xx}, & 0 < x < l,\ t > 0, \\
u(0, t) = u(l, t) = 0, \\
u(x, 0) = \varphi(x).
\end{cases}
$$

解：令 $u = X(x)T(t)$，得 $X'' + \lambda X = 0$，$T' + a^2\lambda T = 0$。特征值 $\lambda_n = \left(\dfrac{n\pi}{l}\right)^2$，所以

$$
u(x, t) = \sum_{n=1}^{\infty} C_n e^{-\left(\frac{n\pi a}{l}\right)^2 t}\sin\frac{n\pi x}{l}, \quad C_n = \frac{2}{l}\int_0^l \varphi(\xi)\sin\frac{n\pi \xi}{l}\, d\xi .
$$

2. 达朗贝尔公式：

$$
u(x, t) = \frac{\varphi(x + at) + \varphi(x - at)}{2} + \frac{1}{2a}\int_{x - at}^{x + at} \psi(s)\, ds
$$
