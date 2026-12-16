#!/usr/bin/env bash
# تكرار المبارزة N مرات — قياس صادق بمتوسط معلن.
# ملاحظة منهجية (تصحيح صادق لمراجعة v1.0.0): الطرفان في هذه المبارزة
# حلّان مكتوبان يدوياً (my_solutions مقابل challenger) — محرك agentx
# نفسه ليس طرفاً هنا. جولة السرعة تقيس زمن التأليف من my_clock_start،
# ولهذا تُجدد المزع الزمني كل جولة ليقيس زمن التحميل والتحقق الفعلي
# لا تاريخ جلسة التأليف الأصلية. للتعميم الحقيقي استخدم:
#   python3 -m agentx.tests.run_textual  (8 مسائل نصية جديدة بمدقق مستقل)
set -u
N=${1:-3}
cd "$(dirname "$0")" || exit 1

for i in $(seq 1 "$N"); do
  python3 -c "import time; open('my_clock_start','w').write(str(time.time()))"
  if python3 run_duel.py >"duel_run${i}.log" 2>&1; then
    cp results.json "results_run${i}.json"
    echo "الجولة ${i}: تم"
  else
    echo "الجولة ${i}: فشلت — السجل duel_run${i}.log"
  fi
done

python3 - <<'EOF'
import glob
import json

runs = sorted(glob.glob("results_run*.json"))
print(f"\n== التكرار الصادق: {len(runs)} جولات ==")
tot = {"challenger": 0, "model": 0, "tie": 0}
speeds = []
for f in runs:
    r = json.load(open(f, encoding="utf-8"))
    s = r["score"]
    m = r["rounds"]["r2_speed"]
    for k in tot:
        tot[k] += s.get(k, 0)
    speeds.append(m["model"]["authoring_s"])
    print(f"{f}: تصويت {s} | تأليف={m['model']['authoring_s']:.2f}s "
          f"تنفيذ={m['model']['execution_ms']:.0f}ms "
          f"منافس={m['challenger_ms']:.1f}ms")
n = len(runs)
if n:
    print("المجموع عبر الجولات:", tot)
    print(f"متوسط زمن التأليف المقاس: {sum(speeds)/n:.2f}s "
          f"± نصف المدى {(max(speeds)-min(speeds))/2:.2f}s")
    print("ملاحظة: جولة الجدة (r4) وحدها تمثل حل مسألة جديدة؛ "
          "التعميم يقاس بمسائل نصية مستقلة عبر run_textual.")
EOF
