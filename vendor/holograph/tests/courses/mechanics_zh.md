# 理论力学 作业 7

1. 单摆的拉格朗日量 $L = \frac{1}{2}ml^2\dot{\theta}^2 + mgl\cos\theta$，写出运动方程。

解：由拉格朗日方程 $\dfrac{d}{dt}\dfrac{\partial L}{\partial \dot{\theta}} - \dfrac{\partial L}{\partial \theta} = 0$，

$$
ml^2\ddot{\theta} + mgl\sin\theta = 0 \quad \Rightarrow \quad \ddot{\theta} + \frac{g}{l}\sin\theta = 0 .
$$

小角度时 $\sin\theta \approx \theta$，周期 $T = 2\pi\sqrt{l/g}$。

2. 刚体绕定轴转动，转动惯量 $I = \int r^2\, dm$。均匀细杆绕端点：$I = \frac{1}{3}ml^2$。

3. 哈密顿正则方程：

$$
\dot{q}_i = \frac{\partial H}{\partial p_i}, \qquad \dot{p}_i = -\frac{\partial H}{\partial q_i}, \qquad i = 1, 2, \dots, s .
$$
