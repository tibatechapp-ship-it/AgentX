"""Base rules — bilingual, anti-hallucination, engineering discipline.

These rules apply to every task before any family fires. Family rules are
separate (each family carries its own).
"""
from __future__ import annotations

from agentx.core.contracts import Rule


def build_base_rules() -> list:
    R = []

    # ------------------------------------------------------------- logic
    R.append(Rule(
        "R-LOG-1", "logic",
        "الأهداف الصريحة في النص أو البيانات تسبق أي استنتاج ضمني عند التعارض.",
        lambda c: True,
        lambda c: c.add_fact("explicit_goals_first", True,
                             source="rule:R-LOG-1")))

    # ------------------------------------------------------- bilingual
    def bil_cond(c):
        return c.facts.get("task_language") in ("ar", "en", "fr", "es",
                                                "mixed")

    R.append(Rule(
        "R-BIL-1", "bilingual",
        "المهمة بأربع لغات بشرية (عربي/إنجليزي/فرنسي/إسباني) أو مزيجها → "
        "نفس الأهداف الكانونية ونفس مسار الحل (التشكيل العربي لا يؤثر على "
        "المطابقة).",
        bil_cond,
        lambda c: c.add_fact("bilingual_normalized", True,
                             source="rule:R-BIL-1")))

    # ------------------------------------------------------------ math
    def scale_cond(c):
        nums = [n for n in (c.facts.get("numbers_in_text") or []) if n >= 100000]
        d = c.data or {}
        data_n = max([v for k, v in d.items() if isinstance(v, int)]
                     or [0])
        return bool(nums) or data_n >= 100000

    R.append(Rule(
        "R-MATH-1", "math",
        "قاعدة الحجم: المقاسات >= 1e5 تتطلب خوارزميات أفضل من التربيعية.",
        scale_cond,
        lambda c: c.add_fact("need_efficient", True, source="rule:R-MATH-1")))

    def nonneg_cond(c):
        edges = (c.data or {}).get("edges") or []
        ws = [e[2] for e in edges if len(e) >= 3
              and isinstance(e[2], (int, float))]
        return bool(ws) and all(w >= 0 for w in ws)

    R.append(Rule(
        "R-MATH-2", "math",
        "الأوزان غير السالبة كلها → Dijkstra مقبول لأقصر مسار.",
        nonneg_cond,
        lambda c: c.add_fact("weights_nonneg", True, source="rule:R-MATH-2")))

    def neg_cond(c):
        edges = (c.data or {}).get("edges") or []
        ws = [e[2] for e in edges if len(e) >= 3
              and isinstance(e[2], (int, float))]
        return any(w < 0 for w in ws)

    R.append(Rule(
        "R-MATH-3", "math",
        "أي وزن سالب → Dijkstra مرفوض؛ استخدم Bellman-Ford.",
        neg_cond,
        lambda c: c.add_fact("weights_neg", True, source="rule:R-MATH-3")))

    def samples_cond(c):
        return bool(c.facts.get("goal_verify"))

    R.append(Rule(
        "R-MATH-4", "math",
        "التحقق بالعينات: >= 120 عينة عشوائية + نقاط حدودية (0, 1, -1).",
        samples_cond,
        lambda c: c.add_fact("verify_samples_min", 120,
                             source="rule:R-MATH-4")))

    # ------------------------------------------------------- programming
    R.append(Rule(
        "R-PRG-1", "programming",
        "بوابة التحقق: لا يُقبل ناتج إلا بعد تنفيذ فعلي ومدقق مستقل.",
        lambda c: True,
        lambda c: c.add_fact("verify_gate", True, source="rule:R-PRG-1")))

    def tie_cond(c):
        return bool(c.facts.get("goal_topo") or c.facts.get("goal_plan")
                    or c.facts.get("goal_topk"))

    R.append(Rule(
        "R-PRG-2", "programming",
        "كسر التعادل محدد ومكتوب (الأولوية ثم المعرف) — لا ترتيب اعتباطي.",
        tie_cond,
        lambda c: c.add_fact("tie_break", "priority_then_id",
                             source="rule:R-PRG-2")))

    # ---------------------------------------------- anti-hallucination
    R.append(Rule(
        "R-ANTIH-1", "anti_hallucination",
        "لا ادعاء بلا مصدر: كل حقيقة تحمل مسقطها (نص/بيانات/تنفيذ/قاعدة) "
        "وكل إجابة تحمل سلسلة الأدلة.",
        lambda c: True,
        lambda c: c.add_fact("provenance_required", True,
                             source="rule:R-ANTIH-1")))

    R.append(Rule(
        "R-ANTIH-2", "anti_hallucination",
        "المجهول لا يُخترع: ما لا دليل عليه يُعلَّم UNVERIFIED أو "
        "unresolved صراحة.",
        lambda c: True,
        lambda c: c.add_fact("no_invention", True, source="rule:R-ANTIH-2")))

    # ---------------------------------------------- learning & projects
    def learn_cond(c):
        return bool(c.facts.get("goal_learn"))

    R.append(Rule(
        "R-LRN-1", "learning",
        "عندما لا يعرف: فكك المفهوم → ابحث في القاعدة المتاحة → نفذ مثالاً "
        "→ خزّن الدرس → استدعِه لاحقاً؛ وإن لم يوجد مصدر فالمفهوم unresolved.",
        learn_cond,
        lambda c: c.add_fact("learn_mode", "kb_first",
                             source="rule:R-LRN-1")))

    def plan_cond(c):
        return bool(c.facts.get("goal_plan"))

    R.append(Rule(
        "R-PRJ-1", "projects",
        "التخطيط: التبعيات أولاً (DAG أو أعلن CYCLE)، أقرب بدء لكل مهمة، "
        "والمسار الحرج يحكم مدة المشروع.",
        plan_cond,
        lambda c: c.add_fact("plan_mode", "dag_critical_path",
                             source="rule:R-PRJ-1")))

    def review_cond(c):
        return bool(c.facts.get("goal_report") or
                    c.facts.get("goal_review_errors"))

    R.append(Rule(
        "R-PRJ-2", "projects",
        "مراجعة الأخطاء: تصنيف حسب الخطورة → إصلاح بالترتيب → اختبار انحدار "
        "لكل إصلاح → إعادة تشغيل → توثيق.",
        review_cond,
        lambda c: c.add_fact("review_process", "severity_then_regression",
                             source="rule:R-PRJ-2")))

    def reverse_cond(c):
        return bool(c.facts.get("goal_reverse"))

    R.append(Rule(
        "R-REV-1", "reverse_engineering",
        "الهندسة العكسية: المواصفة قبل التعديل — استخرج البنية والسلوك "
        "ثابتاً من الكود (ast) ثم بِن الاختبارات منه.",
        reverse_cond,
        lambda c: c.add_fact("spec_first", True, source="rule:R-REV-1")))

    def integr_cond(c):
        return bool(c.facts.get("goal_integrations"))

    R.append(Rule(
        "R-INT-1", "integrations",
        "كل تكامل: افحص توفر الأداة → خطّط الأوامر → نفّذ عند التوفر فقط → "
        "تحقق من النتيجة؛ وإلا سلّم خطة جاهزة للتنفيذ.",
        integr_cond,
        lambda c: c.add_fact("integration_policy", "check_then_execute",
                             source="rule:R-INT-1")))

    return R
