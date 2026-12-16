#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
المنافِس (Al-Munafis) — تطبيق مصغّر لحل مسائل الخوارزميات القياسية.
يقرأ نص المسألة (عربي)، يصنّفها إلى إحدى الخوارزميات في مكتبته، يحلها،
ثم يتحقق من إجاباته ضد بنك الاختبارات.

الاستخدام:
    python3 challenger.py --selftest                      # تحقق كامل ضد benchmark_data.json
    python3 challenger.py --classify "نص المسألة"          # إظهار التصنيف فقط
    python3 challenger.py --solve '{"arr":[1,2,3]}' --statement "احسب مجموع عناصر المصفوفة."
"""
import argparse
import bisect
import hashlib
import json
import math
import os
import sys
from functools import reduce

MOD = 10 ** 9 + 7

# ================= الخوارزميات =================

def al_array_sum(arr):
    return sum(arr)


def al_primes_count(n):
    if n < 2:
        return 0
    s = bytearray(b"\x01") * (n + 1)
    s[0] = s[1] = 0
    for i in range(2, math.isqrt(n) + 1):
        if s[i]:
            s[i * i::i] = b"\x00" * len(range(i * i, n + 1, i))
    return sum(s)


def al_gcd_array(arr):
    return reduce(math.gcd, arr)


def al_lis_len(arr):
    """أطول تتابع متزايد بدقة — خوارزمية الصبر O(n log n)."""
    tails = []
    for x in arr:
        i = bisect.bisect_left(tails, x)
        if i == len(tails):
            tails.append(x)
        else:
            tails[i] = x
    return len(tails)


def al_two_sum(arr, target):
    seen = {}
    for j, x in enumerate(arr):
        need = target - x
        if need in seen:
            return [seen[need], j]
        if x not in seen:
            seen[x] = j
    return None


def al_is_palindrome(s):
    t = ''.join(ch.lower() for ch in s if ch.isalnum())
    return t == t[::-1]


def _fib_pair(k):
    if k == 0:
        return (0, 1)
    a, b = _fib_pair(k >> 1)
    c = (a * ((2 * b - a) % MOD)) % MOD
    d = (a * a + b * b) % MOD
    if k & 1:
        return (d, (c + d) % MOD)
    return (c, d)


def al_fib_mod(n):
    return _fib_pair(n)[0]


def al_sort_asc(arr):
    return sorted(arr)


def al_is_balanced(s):
    pairs = {')': '(', ']': '[', '}': '{'}
    st = []
    for c in s:
        if c in '([{':
            st.append(c)
        elif c in pairs:
            if not st or st[-1] != pairs[c]:
                return False
            st.pop()
    return not st


def al_max_subarray(arr):
    best = cur = arr[0]
    for x in arr[1:]:
        cur = x if cur < 0 else cur + x
        best = max(best, cur)
    return best


def al_binary_search(arr, target):
    i = bisect.bisect_left(arr, target)
    return i if i < len(arr) and arr[i] == target else -1


def al_pow_mod(a, b):
    return pow(a, b, MOD)


SOLVERS = {
    "array_sum": al_array_sum,
    "primes_count": al_primes_count,
    "gcd_array": al_gcd_array,
    "lis_len": al_lis_len,
    "two_sum": al_two_sum,
    "is_palindrome": al_is_palindrome,
    "fib_mod": al_fib_mod,
    "sort_asc": al_sort_asc,
    "is_balanced": al_is_balanced,
    "max_subarray": al_max_subarray,
    "binary_search": al_binary_search,
    "pow_mod": al_pow_mod,
}

# ================= التصنيف من نص المسألة =================
# كل قاعدة تُطابق عبارة مميزة كاملة في نص المسألة؛ أكثر من قاعدة متطابقة = التباس = رفض صريح.
RULES = [
    ("array_sum", ["مجموع عناصر المصفوفة"]),
    ("primes_count", ["الأعداد الأولية"]),
    ("gcd_array", ["القاسم المشترك الأكبر"]),
    ("lis_len", ["أطول تتابع متزايد"]),
    ("two_sum", ["زوج الفهارس", "الهدف"]),
    ("is_palindrome", ["متلازمة"]),
    ("fib_mod", ["فيبوناتشي"]),
    ("sort_asc", ["رتب عناصر", "تصاعدي"]),
    ("is_balanced", ["الأقواس", "متوازنة"]),
    ("max_subarray", ["أكبر مجموع لتتابع متصل"]),
    ("binary_search", ["البحث الثنائي"]),
    ("pow_mod", ["mod", "^"]),
]


def classify(statement):
    st = statement.lower()
    matched = [pid for pid, phrases in RULES
               if all(p.lower() in st for p in phrases)]
    return matched[0] if len(matched) == 1 else None


def solve_by_statement(statement, args):
    pid = classify(statement)
    if pid is None:
        return {"solved": False, "reason": "المسألة خارج مكتبة الخوارزميات المعرّفة"}
    return {"solved": True, "rule": pid, "answer": SOLVERS[pid](**args)}


# ================= التحقق ضد البنك =================

def _cano(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))


def _sha(obj):
    return hashlib.sha256(_cano(obj).encode('utf-8')).hexdigest()


def _resolve(v, data):
    if isinstance(v, str) and v.startswith("$"):
        return data[v[1:]]
    if isinstance(v, dict):
        return {k: _resolve(x, data) for k, x in v.items()}
    if isinstance(v, list):
        return [_resolve(x, data) for x in v]
    return v


def run_benchmark(bench_path):
    with open(bench_path, encoding="utf-8") as f:
        bench = json.load(f)
    data = bench["data"]
    grand_ok = grand_n = 0
    rows = []
    t_all = 0.0
    for p in bench["problems"]:
        pid = classify(p["statement"])
        is_novel = p["id"].startswith("r4")  # خارج المكتبة عمدًا — الفشل متوقع
        ok = 0
        t0 = __import__("time").perf_counter()
        for t in p["tests"]:
            args = _resolve(t["args"], data)
            if pid is None:
                res = None
            else:
                res = SOLVERS[pid](**args)
            if "expect_sha" in t:
                good = res is not None and _sha(res) == t["expect_sha"]
            else:
                good = _cano(res) == _cano(t["expect"])
            ok += good
        dt = (__import__("time").perf_counter() - t0) * 1000
        t_all += dt
        n = len(p["tests"])
        if not is_novel:
            grand_ok += ok
            grand_n += n
        rows.append((p["id"], p["title"], pid is not None, ok, n, dt))
        if is_novel:
            flag = "↔ خارج المكتبة (متوقع)" if ok == 0 else "!؟"
        else:
            flag = "✓" if ok == n else "✗✗✗"
        print(f"  {p['id']:9s} {p['title'][:24]:26s} تصنيف={'نعم' if pid else 'لا'} "
              f"{ok}/{n} ({dt:8.1f} ms) {flag}")
    print(f"\n  الإجمالي (المسائل القياسية): {grand_ok}/{grand_n} اختبارًا | زمن الحل والتحقق: {t_all:.1f} ms")
    if grand_ok != grand_n:
        print("  فشل الاختبار الذاتي!")
        return 1
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", nargs="?", const="benchmark_data.json",
                    default=None)
    ap.add_argument("--classify")
    ap.add_argument("--solve")
    ap.add_argument("--statement", default="")
    ns = ap.parse_args()

    if ns.selftest:
        path = ns.selftest
        if not os.path.exists(path):
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ns.selftest)
        print(f"== الاختبار الذاتي للمنافِس ضد: {path} ==")
        sys.exit(run_benchmark(path))
    if ns.classify:
        print(json.dumps({"rule": classify(ns.classify)}, ensure_ascii=False))
        sys.exit(0)
    if ns.solve:
        out = solve_by_statement(ns.statement, json.loads(ns.solve))
        print(json.dumps(out, ensure_ascii=False))
        sys.exit(0)
    ap.print_help()


if __name__ == "__main__":
    main()
