# Quantum Mechanics I — Problem Set 4

1. A particle in an infinite square well of width $a$ has eigenfunctions $\psi_n(x) = \sqrt{\frac{2}{a}}\sin\frac{n\pi x}{a}$. Show that they are orthonormal.

$$
\int_0^a \psi_m^*(x)\psi_n(x)\, dx = \frac{2}{a}\int_0^a \sin\frac{m\pi x}{a}\sin\frac{n\pi x}{a}\, dx = \delta_{mn}.
$$

2. Compute the commutator $[\hat{x}, \hat{p}]$.

Acting on a test function $f(x)$, with $\hat{p} = -i\hbar\frac{\partial}{\partial x}$,

$$
[\hat{x}, \hat{p}] f = -i\hbar\left(x \frac{\partial f}{\partial x} - \frac{\partial (x f)}{\partial x}\right) = i\hbar f,
$$

so $[\hat{x}, \hat{p}] = i\hbar$.

3. For the harmonic oscillator, $\hat{a}|n\rangle = \sqrt{n}\,|n-1\rangle$ and $\hat{a}^\dagger|n\rangle = \sqrt{n+1}\,|n+1\rangle$. Find $\langle n | \hat{x}^2 | n \rangle$.

Solution. With $\hat{x} = \sqrt{\frac{\hbar}{2m\omega}}\left(\hat{a} + \hat{a}^\dagger\right)$,

$$
\langle n | \hat{x}^2 | n \rangle = \frac{\hbar}{2m\omega}(2n + 1).
$$
