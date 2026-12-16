"""Bridge eval: 20 natural phrasings (15 paraphrase + 5 keyword styles)
across 15 families. Accept threshold: >= 90% correct routing (18/20),
per the Phase 1 acceptance criterion. Deterministic provider only.
"""
from __future__ import annotations

import json
from pathlib import Path

from agentx.bridge import Bridge, HeuristicProvider
from agentx.families import default_registry

REPORT_DIR = Path(__file__).resolve().parents[1] / "report"
ACCEPT_MIN = 18  # 18/20 = 90%

PHRASINGS = [
    # --- 15 paraphrases (same texts as the hybrid suite) ---
    ("احسب المؤشرات الوصفية لعمود الراتب من الجدول المرفق.", "data_analysis"),
    ("Build a statistical profile of the numbers table below.", "data_analysis"),
    ("دقق في المقتطف البرمجي التالي واذكر ملاحظاتك قبل التنفيذ.", "code_review"),
    ("Look over the code snippet and note anything questionable before running it.", "code_review"),
    ("Hand out the tasks below across three machines, keeping loads even, and tell me the final completion time.", "scheduling"),
    ("قسّم العمل بين ثلاثة منفذين وأخبرني كم ساعة حتى انتهاء آخر مهمة.", "scheduling"),
    ("دوّن ما جرى في ملف السجل المرفق: مستوياته وأخطاؤه.", "log_analysis"),
    ("Go through the events file below and summarize severity counts.", "log_analysis"),
    ("For the passage below, tell me the number of words and sentences.", "text_metrics"),
    ("الفقرة التالية تحتاج قياساً دقيقاً لأعداد الكلمات والجمل.", "text_metrics"),
    ("أوجه الاختلاف بين النسختين المرفقتين: ما تغير وما أضيف وما حذف؟", "doc_compare"),
    ("Spot the differences in the two configurations attached.", "doc_compare"),
    ("Restructure the fields below into the output contract: rename per mapping, drop the private field.", "schema_copy"),
    ("أعد بناء الحقول حسب القواعد المرفقة مع الحفاظ على الترتيب.", "schema_copy"),
    ("أخطاء التشغيل الأخيرة تحتاج ترتيباً وخطة، رتبها حسب الخطورة مع خطوة تحقق بعد كل إصلاح.", "reporting"),
    # --- 5 keyword-style phrasings ---
    ("Find the shortest path distances between the nodes.", "graph"),
    ("خطّط تنفيذ المشروع بالتبعيات واذكر المسار الحرج.", "planning"),
    ("Which programming language is each snippet written in?", "multilang"),
    ("Four threads increment a shared counter; use mutual exclusion.", "threads"),
    ("لا أعرف ما معنى هذا المصطلح، علمني من القاعدة المرفقة.", "learning"),
]


def run_bridge_eval(verbose: bool = True) -> dict:
    registry = default_registry()
    bridge = Bridge(provider=HeuristicProvider())
    rows = []
    for text, expected in PHRASINGS:
        cands = bridge.route(text, registry)
        got = cands[0].family if cands else ""
        rows.append({"text": text[:70], "expected": expected,
                     "routed": got, "ok": got == expected,
                     "score": cands[0].score if cands else 0.0})
    correct = sum(1 for r in rows if r["ok"])
    report = {
        "provider": "heuristic",
        "total": len(rows),
        "correct": correct,
        "accuracy": round(100 * correct / len(rows), 1),
        "accept_min": ACCEPT_MIN,
        "accepted": correct >= ACCEPT_MIN,
        "rows": rows,
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    from agentx.reporting import write_report
    write_report(REPORT_DIR / "bridge_report.json", "bridge_eval", report)
    if verbose:
        for r in rows:
            mark = "OK " if r["ok"] else "MISS"
            print(f"{mark} exp={r['expected']:16} got={r['routed']:16} "
                  f"score={r['score']:.0f}  {r['text']}")
        print(f"\nBridge routing: {correct}/{len(rows)} = "
              f"{report['accuracy']}% (accept >= {ACCEPT_MIN}/20)")
        print("report -> agentx/report/bridge_report.json")
    return report


def main() -> int:
    run_bridge_eval()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
