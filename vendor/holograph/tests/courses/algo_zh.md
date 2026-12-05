# 数据结构与算法 作业 3

1. 证明归并排序的时间复杂度为 $O(n \log n)$。

解：设 $T(n)$ 为排序 $n$ 个元素的时间，则 $T(n) = 2T(n/2) + cn$。由主定理，$a = 2$，$b = 2$，$f(n) = \Theta(n) = \Theta(n^{\log_b a})$，所以 $T(n) = \Theta(n \log n)$。

2. 写出二分查找的伪代码。

```
BinarySearch(A, x):
    lo = 0, hi = n - 1
    while lo <= hi:
        mid = (lo + hi) / 2
        if A[mid] == x: return mid
        if A[mid] < x: lo = mid + 1
        else: hi = mid - 1
    return -1
```

3. 递推式 $F_n = F_{n-1} + F_{n-2}$，$F_0 = 0$，$F_1 = 1$。证明 $F_n = \dfrac{\varphi^n - \psi^n}{\sqrt{5}}$，其中 $\varphi = \dfrac{1 + \sqrt{5}}{2}$，$\psi = \dfrac{1 - \sqrt{5}}{2}$。
