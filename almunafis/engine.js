/* المنافِس — محرك JavaScript (نقل مطابق لمحرك Python) يعمل في المتصفح وNode */
(function (global) {
  'use strict';
  const MOD = 1000000007n;

  function arraySum(arr) { let s = 0; for (const x of arr) s += x; return s; }

  function primesCount(n) {
    n = Number(n);
    if (n < 2) return 0;
    const s = new Uint8Array(n + 1).fill(1);
    s[0] = 0; s[1] = 0;
    for (let i = 2; i * i <= n; i++) if (s[i]) for (let j = i * i; j <= n; j += i) s[j] = 0;
    let c = 0; for (let i = 2; i <= n; i++) if (s[i]) c++;
    return c;
  }

  function gcd(a, b) { a = Math.abs(a); b = Math.abs(b); while (b) { const t = a % b; a = b; b = t; } return a; }
  function gcdArray(arr) { let g = arr[0]; for (let i = 1; i < arr.length; i++) g = gcd(g, arr[i]); return g; }

  function lisLen(arr) {
    const tails = [];
    for (const x of arr) {
      let lo = 0, hi = tails.length;
      while (lo < hi) { const m = (lo + hi) >> 1; if (tails[m] < x) lo = m + 1; else hi = m; }
      if (lo === tails.length) tails.push(x); else tails[lo] = x;
    }
    return tails.length;
  }

  function twoSum(arr, target) {
    const seen = new Map();
    for (let j = 0; j < arr.length; j++) {
      const need = target - arr[j];
      if (seen.has(need)) return [seen.get(need), j];
      if (!seen.has(arr[j])) seen.set(arr[j], j);
    }
    return null;
  }

  function isPalindrome(s) {
    const t = Array.from(s).filter(c => /\p{L}|\p{N}/u.test(c)).map(c => c.toLowerCase()).join('');
    return t === Array.from(t).reverse().join('');
  }

  function fibPair(k) {
    if (k === 0n) return [0n, 1n];
    const [a, b] = fibPair(k >> 1n);
    const c = (a * (((2n * b - a) % MOD + MOD) % MOD)) % MOD;
    const d = (a * a + b * b) % MOD;
    return (k & 1n) ? [d, (c + d) % MOD] : [c, d];
  }
  function fibMod(n) { return Number(fibPair(BigInt(n))[0]); }

  function sortAsc(arr) { return Array.from(arr).sort((x, y) => x - y); }

  function isBalanced(s) {
    const m = { ')': '(', ']': '[', '}': '{' };
    const st = [];
    for (const c of s) {
      if (c === '(' || c === '[' || c === '{') st.push(c);
      else if (m[c] !== undefined) { if (st.length === 0 || st.pop() !== m[c]) return false; }
    }
    return st.length === 0;
  }

  function maxSubarray(arr) {
    let best = arr[0], cur = arr[0];
    for (let i = 1; i < arr.length; i++) { cur = Math.max(arr[i], cur + arr[i]); best = Math.max(best, cur); }
    return best;
  }

  function binarySearch(arr, target) {
    let lo = 0, hi = arr.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (arr[m] < target) lo = m + 1; else hi = m; }
    return lo < arr.length && arr[lo] === target ? lo : -1;
  }

  function powMod(a, b) {
    let r = 1n, base = BigInt(a) % MOD, e = BigInt(b);
    while (e > 0n) { if (e & 1n) r = r * base % MOD; base = base * base % MOD; e >>= 1n; }
    return Number(r);
  }

  const SOLVERS = {
    array_sum: a => arraySum(a.arr),
    primes_count: a => primesCount(a.n),
    gcd_array: a => gcdArray(a.arr),
    lis_len: a => lisLen(a.arr),
    two_sum: a => twoSum(a.arr, Number(a.target)),
    is_palindrome: a => isPalindrome(a.s),
    fib_mod: a => fibMod(a.n),
    sort_asc: a => sortAsc(a.arr),
    is_balanced: a => isBalanced(a.s),
    max_subarray: a => maxSubarray(a.arr),
    binary_search: a => binarySearch(a.arr, Number(a.target)),
    pow_mod: a => powMod(a.a, a.b),
  };

  const RULES = [
    ["array_sum", ["مجموع عناصر المصفوفة"]],
    ["primes_count", ["الأعداد الأولية"]],
    ["gcd_array", ["القاسم المشترك الأكبر"]],
    ["lis_len", ["أطول تتابع متزايد"]],
    ["two_sum", ["زوج الفهارس", "الهدف"]],
    ["is_palindrome", ["متلازمة"]],
    ["fib_mod", ["فيبوناتشي"]],
    ["sort_asc", ["رتب عناصر", "تصاعدي"]],
    ["is_balanced", ["الأقواس", "متوازنة"]],
    ["max_subarray", ["أكبر مجموع لتتابع متصل"]],
    ["binary_search", ["البحث الثنائي"]],
    ["pow_mod", ["mod", "^"]],
  ];

  function classify(statement) {
    const st = String(statement).toLowerCase();
    const matched = RULES.filter(([, ph]) => ph.every(p => st.includes(p.toLowerCase()))).map(([id]) => id);
    return matched.length === 1 ? matched[0] : null;
  }

  function solveByStatement(statement, args) {
    const pid = classify(statement);
    if (pid === null) return { solved: false, reason: 'المسألة خارج مكتبة الخوارزميات المعرّفة' };
    return { solved: true, rule: pid, answer: SOLVERS[pid](args) };
  }

  const api = {
    SOLVERS, RULES, classify, solveByStatement,
    solveById: (pid, args) => SOLVERS[pid](args),
  };
  global.AlMunafis = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
