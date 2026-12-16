/* اختبار محرك JavaScript للمنافِس ضد نفس بنك الاختبارات (الاختبارات الصغيرة + التحقق من التصنيف) */
'use strict';
const fs = require('fs');
const path = require('path');
const E = require(path.join(__dirname, 'engine.js'));

const benchPath = process.argv[2] || path.join(__dirname, 'benchmark_data.json');
const bench = JSON.parse(fs.readFileSync(benchPath, 'utf8'));

let total = 0, passed = 0, failed = [];
const t0 = process.hrtime.bigint();

for (const p of bench.problems) {
  if (p.id.startsWith('r4')) continue; // مسألة الجِدّة: خارج مكتبة المحرك بالتصميم (تُحاكم في جولة Python)
  const pid = E.classify(p.statement);
  if (pid !== expectRule(p)) failed.push(`${p.id}: فشل التصنيف (حصل=${pid})`);

  for (const t of p.tests) {
    if (t.big) continue; // الاختبارات الضخمة تُنفَّذ في Python (انظر README)
    total++;
    const args = t.args;
    let ans = null, ok = false;
    try {
      ans = E.SOLVERS[pid](args);
      ok = JSON.stringify(ans) === JSON.stringify(t.expect);
    } catch (e) { ok = false; }
    if (ok) passed++; else failed.push(`${p.id}/${t.name}: حصل=${JSON.stringify(ans)} توقّع=${JSON.stringify(t.expect)}`);
  }
}

function expectRule(p) {
  // ربط معرف المسألة باسم القاعدة في المحرك
  const map = {
    p01: 'array_sum', p02: 'primes_count', p03: 'gcd_array', p04: 'lis_len',
    p05: 'two_sum', p06: 'is_palindrome', p07: 'fib_mod', p08: 'sort_asc',
    p09: 'is_balanced', p10: 'max_subarray', p11: 'binary_search', p12: 'pow_mod',
  };
  return map[p.id];
}

const ms = Number(process.hrtime.bigint() - t0) / 1e6;
console.log(`اختبار محرك JS: ${passed}/${total} اختبارًا صغيرًا في ${ms.toFixed(1)} ms`);
if (failed.length) {
  console.log('فشل:');
  for (const f of failed) console.log('  - ' + f);
  process.exit(1);
}
console.log('محرك JavaScript مطابق تمامًا للمرجع ✓');
