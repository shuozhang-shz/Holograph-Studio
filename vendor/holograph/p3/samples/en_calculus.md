# Calculus Homework 5

1. Find the limit $\lim_{x \to 0} \frac{\sin x - x}{x^{3}}$.

Solution: By Taylor's formula, $\sin x = x - \frac{x^{3}}{6} + o(x^{3})$, so the numerator behaves like $-\frac{x^{3}}{6}$ near zero and

$$\lim_{x \to 0} \frac{\sin x - x}{x^{3}} = -\frac{1}{6}$$

2. Evaluate the integral $\int_{0}^{1} x e^{x} dx$.

Solution: Integrate by parts with $u = x$ and $dv = e^{x} dx$. Then $du = dx$, $v = e^{x}$, and

$$\int_{0}^{1} x e^{x} dx = [x e^{x}]_{0}^{1} - \int_{0}^{1} e^{x} dx = e - (e - 1) = 1$$

3. Show that the series $\sum_{k=1}^{\infty} \frac{1}{k(k+1)}$ converges and find its sum.

Solution: Since $\frac{1}{k(k+1)} = \frac{1}{k} - \frac{1}{k+1}$, the partial sums telescope:

$$S_{n} = \sum_{k=1}^{n} \frac{1}{k(k+1)} = 1 - \frac{1}{n+1}$$

Hence $S_{n} \to 1$ as $n \to \infty$, so the series converges and its sum is 1.

4. Find the maximum of $f(x) = x e^{-x}$ on $[0, \infty)$.

Solution: $f'(x) = (1 - x) e^{-x}$, which is positive for $x < 1$ and negative for $x > 1$. So the maximum is $f(1) = \frac{1}{e}$.

5. Let $y = \sqrt{1 + x^{2}}$. Compute $y'$ and $y''$.

Solution: By the chain rule $y' = \frac{x}{\sqrt{1 + x^{2}}}$, and by the quotient rule

$$y'' = \frac{\sqrt{1 + x^{2}} - \frac{x^{2}}{\sqrt{1 + x^{2}}}}{1 + x^{2}} = \frac{1}{(1 + x^{2})^{3/2}}$$

6. Find the area between $y = x^{2}$ and $y = 2x$.

Solution: The curves meet at $x = 0$ and $x = 2$, and $2x \geq x^{2}$ in between, so

$$S = \int_{0}^{2} (2x - x^{2}) dx = 4 - \frac{8}{3} = \frac{4}{3}$$

7. Solve the differential equation $y' = 2xy$ with $y(0) = 1$.

Solution: Separating variables, $\frac{dy}{y} = 2x dx$, so $\ln y = x^{2} + C$. The initial condition gives $C = 0$, hence $y = e^{x^{2}}$.

8. Find the Taylor series of $\ln(1 + x)$ about $x = 0$.

Solution: Since $\frac{1}{1 + x} = 1 - x + x^{2} - \cdots$ for $|x| < 1$, integrating term by term gives

$$\ln(1 + x) = x - \frac{x^{2}}{2} + \frac{x^{3}}{3} - \cdots = \sum_{n=1}^{\infty} \frac{(-1)^{n-1}}{n} x^{n}$$

9. Evaluate $\lim_{n \to \infty} \left( 1 + \frac{2}{n} \right)^{n}$.

Solution: Write it as $\left( \left( 1 + \frac{2}{n} \right)^{n/2} \right)^{2}$; the inner part tends to $e$, so the limit is $e^{2}$.
