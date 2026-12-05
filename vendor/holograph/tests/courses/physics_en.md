# Physics 2 — Problem Set 6

**Problem 1.** A point charge $q$ sits at the center of a sphere of radius $R$. Find the electric flux through the sphere and the field at distance $r$.

By Gauss's law,

$$
\oint_S \vec{E} \cdot d\vec{A} = \frac{q}{\varepsilon_0}, \qquad E(r) = \frac{1}{4\pi\varepsilon_0}\frac{q}{r^2}.
$$

**Problem 2.** An RC circuit with $R = 2\,\mathrm{k\Omega}$ and $C = 5\,\mu\mathrm{F}$ is charged by a battery of $\varepsilon = 12\,\mathrm{V}$.

(a) The time constant is $\tau = RC = 10\,\mathrm{ms}$.

(b) The charge on the capacitor is

$$
q(t) = C\varepsilon\left(1 - e^{-t/\tau}\right),
$$

so after $t = 2\tau$ we have $q \approx 0.865\, C\varepsilon = 51.9\,\mu\mathrm{C}$.

**Problem 3.** Maxwell's equations in differential form:

\begin{align}
\nabla \cdot \vec{E} &= \frac{\rho}{\varepsilon_0}, & \nabla \cdot \vec{B} &= 0, \\
\nabla \times \vec{E} &= -\frac{\partial \vec{B}}{\partial t}, & \nabla \times \vec{B} &= \mu_0 \vec{J} + \mu_0\varepsilon_0 \frac{\partial \vec{E}}{\partial t}.
\end{align}
