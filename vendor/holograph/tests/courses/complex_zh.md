# 复变函数 作业 5

1. 计算积分 $\oint_{|z|=2} \dfrac{e^z}{z(z-1)}\, dz$。

解：被积函数在 $|z| < 2$ 内有两个一阶极点 $z = 0$ 和 $z = 1$。

\begin{align*}
\operatorname{Res}_{z=0} &= \lim_{z \to 0} \frac{e^z}{z - 1} = -1, \\
\operatorname{Res}_{z=1} &= \lim_{z \to 1} \frac{e^z}{z} = e,
\end{align*}

由留数定理，原式 $= 2\pi i\,(e - 1)$。

2. 把 $f(z) = \dfrac{1}{(z-1)(z-2)}$ 在 $1 < |z| < 2$ 内展开成洛朗级数。

解：

$$
f(z) = \frac{1}{z-2} - \frac{1}{z-1} = -\sum_{n=0}^{\infty} \frac{z^n}{2^{n+1}} - \sum_{n=1}^{\infty} \frac{1}{z^n}
$$

3. 验证 $u = x^2 - y^2$ 是调和函数，并求解析函数 $f(z) = u + iv$。

解：$\dfrac{\partial^2 u}{\partial x^2} + \dfrac{\partial^2 u}{\partial y^2} = 2 - 2 = 0$。由柯西—黎曼方程 $u_x = v_y$，$u_y = -v_x$，得 $v = 2xy + C$，所以 $f(z) = z^2 + iC$。
