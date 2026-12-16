# -*- coding: utf-8 -*-
"""
المنافسة الرسمية: المنافِس (challenger.py) مقابل النموذج (my_solutions.py).
الجولات:
  R1 الدقة على البنك القياسي المشترك (66 اختبارًا) — المسألة الابتكارية r4 مستبعدة هنا ولها جولة خاصة.
  R2 السرعة من التكليف إلى إجابة مُتحقَّق منها (النموذج: تأليف+تنفيذ | المنافِس: تشغيل كامل).
  R3 الإجهاد: 100 تكرار متتالٍ لكامل المنهج.
  R4 الجِدّة: مسألة خارج مكتبة المنافِس.
كل الأرقام تُحسب هنا بالكود وتُكتب في results.json.
"""
import hashlib
import json
import os
import platform
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import challenger  # noqa: E402
import my_solutions  # noqa: E402

BENCH_PATH = os.path.join(HERE, "benchmark_data.json")
CLOCK_START = os.path.join(HERE, "my_clock_start")


def load_bench():
    with open(BENCH_PATH, encoding="utf-8") as f:
        return json.load(f)


def resolve(v, data):
    if isinstance(v, str) and v.startswith("$"):
        return data[v[1:]]
    if isinstance(v, dict):
        return {k: resolve(x, data) for k, x in v.items()}
    if isinstance(v, list):
        return [resolve(x, data) for x in v]
    return v


def cano(o):
    return json.dumps(o, ensure_ascii=False, separators=(',', ':'))


def sha(o):
    return hashlib.sha256(cano(o).encode('utf-8')).hexdigest()


def check(ans, t):
    if "expect_sha" in t:
        return ans is not None and sha(ans) == t["expect_sha"]
    return cano(ans) == cano(t["expect"])


def main():
    bench = load_bench()
    data = bench["data"]
    problems = bench["problems"]

    # ---------- R1+R4: المنافِس (يصنّف من النص ثم يحل) ----------
    ch_rows = []
    t0 = time.perf_counter()
    for p in problems:
        pid = challenger.classify(p["statement"])
        ok = 0
        for t in p["tests"]:
            args = resolve(t["args"], data)
            if pid is None:
                ans = None
            else:
                ans = challenger.SOLVERS[pid](**args)
            ok += check(ans, t)
        ch_rows.append({"id": p["id"], "classified": pid, "passed": ok,
                        "total": len(p["tests"]), "solved": ok == len(p["tests"])})
    ch_ms = (time.perf_counter() - t0) * 1000

    # ---------- R1+R4: النموذج (حلول مكتوبة يدويًا) ----------
    def my_key(pid):
        return next(k for k in my_solutions.SOLVERS if k == pid or k.startswith(pid + "_"))

    my_rows = []
    for p in problems:
        fn = my_solutions.SOLVERS[my_key(p["id"])]
        ok = 0
        for t in p["tests"]:
            args = resolve(t["args"], data)
            ok += check(fn(**args), t)
        my_rows.append({"id": p["id"], "passed": ok,
                        "total": len(p["tests"]), "solved": ok == len(p["tests"])})
    my_exec_ms = 0.0  # يُقاس أدناه بدقة داخل نافذة زمنية واحدة

    t0 = time.perf_counter()
    for p in problems:
        fn = my_solutions.SOLVERS[my_key(p["id"])]
        for t in p["tests"]:
            args = resolve(t["args"], data)
            if not check(fn(**args), t):
                print(f"!! فشل حل النموذج في {p['id']}/{t['name']}")
    my_exec_ms = (time.perf_counter() - t0) * 1000

    # زمن النموذج الكلي = من لحظة بدء التأليف (my_clock_start) حتى اكتمال التحقق أعلاه (الآن)
    authoring_s = time.time() - float(open(CLOCK_START).read().strip())

    # ---------- R3: الإجهاد — المنافِس 100 مرة (حل فقط، دون تحقق) ----------
    STRESS = 100
    t0 = time.perf_counter()
    for _ in range(STRESS):
        for p in problems:
            pid = challenger.classify(p["statement"])
            if pid is not None:
                for t in p["tests"]:
                    challenger.SOLVERS[pid](**resolve(t["args"], data))
    stress_ms = (time.perf_counter() - t0) * 1000

    # ---------- التجميع والحساب ----------
    std = [p for p in problems if not p["id"].startswith("r4")]
    novel = [p for p in problems if p["id"].startswith("r4")]
    ch_std = next(r for r in ch_rows if r["id"] == novel[0]["id"])  # placeholder (replaced below)

    ch_std_ok = sum(r["passed"] for r in ch_rows if not r["id"].startswith("r4"))
    ch_std_n = sum(r["total"] for r in ch_rows if not r["id"].startswith("r4"))
    my_std_ok = sum(r["passed"] for r in my_rows if not r["id"].startswith("r4"))
    my_std_n = sum(r["total"] for r in my_rows if not r["id"].startswith("r4"))
    ch_std_solved = sum(1 for r in ch_rows if not r["id"].startswith("r4") and r["solved"])
    my_std_solved = sum(1 for r in my_rows if not r["id"].startswith("r4") and r["solved"])

    ch_r4 = next(r for r in ch_rows if r["id"].startswith("r4"))
    my_r4 = next(r for r in my_rows if r["id"].startswith("r4"))

    ch_total_s = ch_ms / 1000.0
    my_total_s = authoring_s
    my_exec_s = my_exec_ms / 1000.0

    r1 = "tie" if ch_std_ok == my_std_ok else ("model" if my_std_ok > ch_std_ok else "challenger")
    r2 = "challenger" if ch_total_s < my_total_s else "model"
    model_100x_equiv_s = my_total_s * STRESS
    r3 = "challenger" if (stress_ms / 1000.0) < model_100x_equiv_s else "model"
    r4 = "model" if (my_r4["solved"] and not ch_r4["solved"]) else (
        "challenger" if (ch_r4["solved"] and not my_r4["solved"]) else "tie")

    score = {"challenger": sum(1 for w in (r1, r2, r3, r4) if w == "challenger"),
             "model": sum(1 for w in (r1, r2, r3, r4) if w == "model"),
             "tie": sum(1 for w in (r1, r2, r3, r4) if w == "tie")}

    adopted = score["challenger"] >= 2 and (r1 in ("tie", "challenger")) and r2 == "challenger"
    verdict = ("يُعتمد: فاز المنافِس في الأداء البرمجي الصرف (سرعة + إجهاد) دون خسارة في الدقة على البنك المشترك؛ "
               "تبقى المسائل الابتكارية للنموذج/الوكلاء." if adopted
               else "لا يُعتمد حسميًا: أعد المنافسة بعد معالجة مواطن الضعف.")

    results = {
        "meta": {
            "date": time.strftime("%Y-%m-%d %H:%M:%S"),
            "python": platform.python_version(),
            "platform": platform.machine(),
            "methodology": {
                "bank": "13 مسألة، 71 اختبارًا (13 منها ضخم ببصمة sha256)",
                "challenger_time": "تصنيف النص + الحل + التحقق الكامل لكل الاختبارات، واحد end-to-end",
                "model_time": "من بدء التأليف (timestamp قبل كتابة الحلول) حتى اكتمال التحقق من جميع الإجابات",
                "stress": f"حل فقط (دون تحقق) × {STRESS} للمنافِس؛ مقابل النموذج: زمن جولته الكاملة × {STRESS}",
            },
        },
        "per_problem": {
            p["id"]: {"title": p["title"],
                      "challenger": next(r for r in ch_rows if r["id"] == p["id"]),
                      "model": next(r for r in my_rows if r["id"] == p["id"])}
            for p in problems
        },
        "rounds": {
            "r1_accuracy": {"scope": "البنك القياسي المشترك",
                            "challenger": {"tests_passed": ch_std_ok, "tests_total": ch_std_n,
                                           "problems_solved": ch_std_solved,
                                           "percent": round(100 * ch_std_ok / ch_std_n, 2)},
                            "model": {"tests_passed": my_std_ok, "tests_total": my_std_n,
                                      "problems_solved": my_std_solved,
                                      "percent": round(100 * my_std_ok / my_std_n, 2)},
                            "winner": r1},
            "r2_speed": {"challenger_ms": round(ch_ms, 1),
                         "model": {"authoring_s": round(authoring_s, 1),
                                   "execution_ms": round(my_exec_ms, 1)},
                         "model_total_s": round(my_total_s, 1),
                         "speedup_x": round(my_total_s / ch_total_s, 1) if ch_total_s > 0 else None,
                         "winner": r2},
            "r3_stress": {"repeats": STRESS,
                          "challenger_ms": round(stress_ms, 1),
                          "model_equivalent_s": round(model_100x_equiv_s, 1),
                          "winner": r3},
            "r4_novelty": {"statement": novel[0]["statement"],
                           "challenger_solved": ch_r4["solved"],
                           "model_solved": my_r4["solved"],
                           "winner": r4},
        },
        "score": score,
        "adopted": adopted,
        "verdict": verdict,
    }

    with open(os.path.join(HERE, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    # ---------- جدول القراءة ----------
    print("== نتائج المنافسة الرسمية ==\n")
    print(f"{'المسألة':30s} {'المنافِس':>12s} {'النموذج':>12s}")
    for p in problems:
        c = next(r for r in ch_rows if r["id"] == p["id"])
        m = next(r for r in my_rows if r["id"] == p["id"])
        print(f"{p['title'][:28]:30s} {str(c['passed']) + '/' + str(c['total']):>12s} "
              f"{str(m['passed']) + '/' + str(m['total']):>12s}")
    print(f"\nR1 الدقة (البنك المشترك): {ch_std_ok}/{ch_std_n} مقابل {my_std_ok}/{my_std_n} → الفائز: {r1}")
    print(f"R2 السرعة: المنافِس {ch_ms:.1f} ms مقابل النموذج {my_total_s:.1f} s (تأليف {authoring_s:.1f}s + تنفيذ {my_exec_ms:.1f}ms) → {r2} (تفوق ×{my_total_s / ch_total_s:.0f})")
    print(f"R3 الإجهاد (×{STRESS}): المنافِس {stress_ms:.0f} ms مقابل ما يعادل {model_100x_equiv_s:.0f} s للنموذج → {r3}")
    print(f"R4 الجِدّة: المنافِس solved={ch_r4['solved']} مقابل النموذج solved={my_r4['solved']} → {r4}")
    print(f"\nالنتيجة: المنافِس {score['challenger']} — النموذج {score['model']} (تعادل {score['tie']})")
    print(f"الحكم: {verdict}")


if __name__ == "__main__":
    main()
