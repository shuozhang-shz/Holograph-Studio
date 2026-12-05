## Lab Report: Simple Pendulum

Aim: measure the gravitational acceleration $g$ with a simple pendulum of length $l = 0.80$ m. For each trial we timed 30 full oscillations.

| Trial | Total time $t$ / s | Period $T$ / s | $g$ / $m/s^{2}$ |
|---|---|---|---|
| 1 | 53.82 | 1.794 | 9.81 |
| 2 | 53.70 | 1.790 | 9.86 |
| 3 | 53.91 | 1.797 | 9.78 |
| Mean | 53.81 | 1.794 | 9.82 |

From $T = 2\pi\sqrt{\frac{l}{g}}$ we get $g = \frac{4\pi^{2} l}{T^{2}}$, so the mean value is $g = 9.82$ $m/s^{2}$.

Error analysis:

1. Timing: the reaction time is about 0.2 s, but over 30 periods this is only 0.007 s per period.
2. Length: $l$ must be measured to the centre of the bob; forgetting the radius makes $g$ too small.
3. Amplitude: the formula holds for small angles only, so we kept the angle below $5^{\circ}$.

Conclusion: our result differs from the accepted value 9.80 $m/s^{2}$ by about 0.2%, which is within the expected error.

Improvements:

- A light gate would reduce the timing error to below 0.001 s.
- Measuring several lengths and plotting $T^{2}$ against $l$ gives a straight line with slope $\frac{4\pi^{2}}{g}$, which removes the systematic error in $l$.

| Length $l$ / m | Period $T$ / s | $T^{2}$ / $s^{2}$ |
|---|---|---|
| 0.60 | 1.554 | 2.415 |
| 0.80 | 1.794 | 3.218 |
| 1.00 | 2.006 | 4.024 |

The fitted slope is $k = 4.02$ $s^{2}/m$, so $g = \frac{4\pi^{2}}{k} \approx 9.82$ $m/s^{2}$, in agreement with the first method.

Questions:

1. Why do we time 30 oscillations instead of one? Because the reaction time error is shared by all 30 periods.
2. Does the mass of the bob matter? No: the period $T = 2\pi\sqrt{\frac{l}{g}}$ does not depend on the mass.
3. What happens on the Moon, where $g$ is about one sixth of its value on Earth? The period becomes $\sqrt{6} \approx 2.45$ times longer.
