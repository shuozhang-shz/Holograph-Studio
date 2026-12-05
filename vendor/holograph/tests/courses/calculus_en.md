# Calculus III — Homework 8

1. Evaluate the double integral $\iint_D (x^2 + y^2)\, dA$ where $D$ is the disk $x^2 + y^2 \le 4$.

Solution. In polar coordinates,

$$
\iint_D (x^2 + y^2)\, dA = \int_0^{2\pi}\!\!\int_0^2 r^2 \cdot r \, dr\, d\theta = 2\pi \cdot \frac{2^4}{4} = 8\pi .
$$

2. Find the gradient of $f(x, y, z) = x e^{yz}$ and the directional derivative at $(1, 0, 1)$ in the direction $\mathbf{u} = \frac{1}{\sqrt{3}}(1, 1, 1)$.

Solution. $\nabla f = \left(e^{yz},\; xz\,e^{yz},\; xy\,e^{yz}\right)$, so $\nabla f(1,0,1) = (1, 1, 0)$ and

$$
D_{\mathbf{u}} f = \nabla f \cdot \mathbf{u} = \frac{2}{\sqrt{3}} .
$$

3. Determine whether the series converges: $\displaystyle\sum_{n=1}^{\infty} \frac{n!}{n^n}$.

Solution. By the ratio test,

$$
\lim_{n \to \infty} \frac{a_{n+1}}{a_n} = \lim_{n \to \infty} \left(\frac{n}{n+1}\right)^n = \frac{1}{e} < 1,
$$

so the series converges.
