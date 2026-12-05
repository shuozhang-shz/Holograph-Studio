# 热力学与统计物理 作业 3

1. 理想气体等温膨胀，体积从 $V_1$ 变到 $V_2$，求熵变。

解：$dS = \dfrac{\delta Q}{T} = \dfrac{p\,dV}{T} = nR\dfrac{dV}{V}$，积分得

$$
\Delta S = nR\ln\frac{V_2}{V_1} > 0 .
$$

2. 证明麦克斯韦关系 $\left(\dfrac{\partial S}{\partial V}\right)_T = \left(\dfrac{\partial p}{\partial T}\right)_V$。

证明：由 $dF = -S\,dT - p\,dV$，得 $S = -\left(\dfrac{\partial F}{\partial T}\right)_V$，$p = -\left(\dfrac{\partial F}{\partial V}\right)_T$，两者交叉求偏导即得。$\square$

3. 玻尔兹曼分布下单粒子配分函数 $Z_1 = \sum_i g_i e^{-\beta \varepsilon_i}$，内能

$$
U = -N\frac{\partial \ln Z_1}{\partial \beta}, \qquad \beta = \frac{1}{k_B T}.
$$
