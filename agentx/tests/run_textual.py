#!/usr/bin/env python3
"""تشغيل المسائل النصية الجديدة — القياس الصادق للتعميم.

كل مسألة: نص + مدخلات خام + مُدقق مستقل. لا حقائق مهضومة مكتوبة
يدوياً. يطبع جدولاً ويكتب agentx/report/textual_report.json.
الاستخدام: python3 -m agentx.tests.run_textual [--json]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from agentx.core.engine import ReasoningEngine
from agentx.core.memory import MemorySystem
from agentx.families import default_registry
from agentx.tests.textual_problems import all_problems


def main() -> int:
    problems = all_problems()
    rows = []
    t_all = time.perf_counter()
    for p in problems:
        eng = ReasoningEngine(registry=default_registry(), memory=MemorySystem())
        t0 = time.perf_counter()
        sol = eng.solve(p)
        dt = time.perf_counter() - t0
        if sol.success:
            # نجاح المحرك يعني اجتياز المُدقق المستقل داخل solve نفسه
            ok, msg = True, "solver success — المُدقق اجتاز داخل المحرك"
            ans = getattr(sol, "answer", None)
            if isinstance(ans, dict):
                keys = ",".join(sorted(ans.keys()))[:60]
                msg += f" [{keys}]"
        else:
            ok, msg = False, str(sol.error)[:120]
        rows.append({"id": p["id"], "pass": bool(ok), "s": round(dt, 2),
                     "detail": msg})
        print(f"{'PASS' if ok else 'FAIL'}  {p['id']:8s} {dt:5.2f}s  {msg}")
    total_s = time.perf_counter() - t_all
    passed = sum(1 for r in rows if r["pass"])
    print(f"\nالنصية: {passed}/{len(rows)} ({100.0 * passed / len(rows):.1f}%) "
          f"في {total_s:.1f}s")
    out = Path("agentx/report/textual_report.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(
        {"schema": "agentx-textual/1", "passed": passed,
         "total": len(rows), "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"التقرير: {out}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
