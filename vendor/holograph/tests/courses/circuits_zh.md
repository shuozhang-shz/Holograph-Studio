# 电路原理 作业 4

1. 正弦稳态电路中 $u(t) = 10\sqrt{2}\cos(\omega t + 30^\circ)\ \mathrm{V}$，$Z = 3 + j4\ \Omega$，求电流 $i(t)$ 和有功功率。

解：$\dot{U} = 10\angle 30^\circ\ \mathrm{V}$，$|Z| = 5\ \Omega$，阻抗角 $\varphi = \arctan\dfrac{4}{3} = 53.1^\circ$。

$$
\dot{I} = \frac{\dot{U}}{Z} = \frac{10\angle 30^\circ}{5\angle 53.1^\circ} = 2\angle -23.1^\circ\ \mathrm{A}
$$

所以 $i(t) = 2\sqrt{2}\cos(\omega t - 23.1^\circ)\ \mathrm{A}$，$P = UI\cos\varphi = 10 \times 2 \times 0.6 = 12\ \mathrm{W}$。

2. 一阶 RC 电路的三要素法：

$$
u_C(t) = u_C(\infty) + \left[u_C(0_+) - u_C(\infty)\right] e^{-t/\tau}, \quad \tau = R_{eq} C
$$

已知 $u_C(0_+) = 2\ \mathrm{V}$，$u_C(\infty) = 8\ \mathrm{V}$，$\tau = 0.5\ \mathrm{s}$，则 $u_C(t) = 8 - 6e^{-2t}\ \mathrm{V}$，$t \geq 0$。

3. 用节点电压法列方程：

$$
\begin{cases}
\left(\dfrac{1}{R_1} + \dfrac{1}{R_2}\right) U_1 - \dfrac{1}{R_2} U_2 = I_S, \\[2mm]
-\dfrac{1}{R_2} U_1 + \left(\dfrac{1}{R_2} + \dfrac{1}{R_3}\right) U_2 = 0.
\end{cases}
$$
