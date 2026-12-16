# -*- coding: utf-8 -*-
"""حلولي اليدوية للمنافسة — نموذج اللغة يكتبها تحت ضغط الوقت."""
import bisect
import math
from collections import Counter
from functools import reduce

MOD = 10 ** 9 + 7


def array_sum(arr):
    return sum(arr)


def primes_count(n):
    if n < 2:
        return 0
    s = bytearray(b"\x01") * (n + 1)
    s[0] = s[1] = 0
    i = 2
    while i * i <= n:
        if s[i]:
            s[i * i::i] = b"\x00" * len(range(i * i, n + 1, i))
        i += 1
    return sum(s)


def gcd_array(arr):
    return reduce(math.gcd, arr)


def lis_len(arr):
    tails = []
    for x in arr:
        lo = bisect.bisect_left(tails, x)
        if lo == len(tails):
            tails.append(x)
        else:
            tails[lo] = x
    return len(tails)


def two_sum(arr, target):
    seen = {}
    for j, x in enumerate(arr):
        if target - x in seen:
            return [seen[target - x], j]
        seen.setdefault(x, j)
    return None


def is_palindrome(s):
    t = ''.join(c.lower() for c in s if c.isalnum())
    return t == t[::-1]


def fib_mod(n):
    def pair(k):
        if k == 0:
            return (0, 1)
        a, b = pair(k >> 1)
        c = a * ((2 * b - a) % MOD) % MOD
        d = (a * a + b * b) % MOD
        return (d, (c + d) % MOD) if k & 1 else (c, d)
    return pair(n)[0]


def sort_asc(arr):
    return sorted(arr)


def is_balanced(s):
    m = {')': '(', ']': '[', '}': '{'}
    st = []
    for c in s:
        if c in '([{':
            st.append(c)
        elif c in m:
            if not st or st.pop() != m[c]:
                return False
    return not st


def max_subarray(arr):
    best = cur = arr[0]
    for x in arr[1:]:
        cur = max(x, cur + x)
        best = max(best, cur)
    return best


def binary_search(arr, target):
    # بحث ثنائي للحد الأدنى: يعيد أول ظهور للهدف (الإجابة الكانونية مع التكرار)
    lo, hi = 0, len(arr)
    while lo < hi:
        m = (lo + hi) // 2
        if arr[m] < target:
            lo = m + 1
        else:
            hi = m
    return lo if lo < len(arr) and arr[lo] == target else -1


def pow_mod(a, b):
    return pow(a, b, MOD)


def pairs_divisible(arr, k):
    cnt = Counter(x % k for x in arr)
    total = 0
    for r, v in cnt.items():
        comp = (k - r) % k
        if r == comp:
            total += v * (v - 1) // 2
        elif r < comp:
            total += v * cnt.get(comp, 0)
    return total


SOLVERS = {
    "p01_array_sum": array_sum,
    "p02_primes_count": primes_count,
    "p03_gcd_array": gcd_array,
    "p04_lis_len": lis_len,
    "p05_two_sum": two_sum,
    "p06_is_palindrome": is_palindrome,
    "p07_fib_mod": fib_mod,
    "p08_sort_asc": sort_asc,
    "p09_is_balanced": is_balanced,
    "p10_max_subarray": max_subarray,
    "p11_binary_search": binary_search,
    "p12_pow_mod": pow_mod,
    "r4_novel": pairs_divisible,
}
