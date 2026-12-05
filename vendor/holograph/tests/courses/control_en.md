# Control Systems — Homework 3

1. A unity-feedback system has open-loop transfer function $G(s) = \dfrac{K}{s(s+2)}$. Find $K$ so that the damping ratio is $\zeta = 0.5$.

Solution. The closed-loop transfer function is

$$
T(s) = \frac{G(s)}{1 + G(s)} = \frac{K}{s^2 + 2s + K}, \qquad \omega_n^2 = K, \quad 2\zeta\omega_n = 2.
$$

So $\omega_n = 2$ and $K = 4$. The overshoot is $M_p = e^{-\pi\zeta/\sqrt{1 - \zeta^2}} \approx 16.3\%$.

2. Routh array for $s^3 + 3s^2 + 2s + K = 0$:

| $s^3$ | 1 | 2 |
|---|---|---|
| $s^2$ | 3 | $K$ |
| $s^1$ | $\frac{6 - K}{3}$ | 0 |
| $s^0$ | $K$ | |

The system is stable for $0 < K < 6$.
