# Signals and Systems — Homework 5

1. Find the Fourier transform of $x(t) = e^{-at}u(t)$, $a > 0$.

$$
X(j\omega) = \int_{-\infty}^{\infty} x(t) e^{-j\omega t}\, dt = \int_0^{\infty} e^{-(a + j\omega)t}\, dt = \frac{1}{a + j\omega}.
$$

2. A causal LTI system is described by $y''(t) + 3y'(t) + 2y(t) = x(t)$. Find $H(s)$ and the impulse response.

Solution. Taking the Laplace transform,

\begin{align*}
H(s) &= \frac{Y(s)}{X(s)} = \frac{1}{s^2 + 3s + 2} = \frac{1}{s+1} - \frac{1}{s+2}, \\
h(t) &= \left(e^{-t} - e^{-2t}\right) u(t).
\end{align*}

3. The $z$-transform of $x[n] = \left(\frac{1}{2}\right)^n u[n]$ is $X(z) = \dfrac{1}{1 - \frac{1}{2}z^{-1}}$, with ROC $|z| > \frac{1}{2}$.

4. Convolution: $y[n] = \sum_{k=-\infty}^{\infty} x[k]\, h[n-k]$.
