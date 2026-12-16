"""learning — كيف يبحث ويتعلم عندما لا يعرف.

فكك المفهوم المجهول → ابحث في قاعدة المعرفة المتاحة → خذ التعريف والمثال
كما هما (بلا إعادة صياغة تُدخل أخطاء) → خزّن الدرس في الذاكرة → أعد
استدعاءه لاحقاً. المفهوم الغائب من القاعدة يُعلَم unresolved — لا تخمين.
"""
from __future__ import annotations

from agentx.core.contracts import Family, Plan, Rule, Schema

STUDY_PLAN = [
    "اقرأ التعريف من المصدر المذكور (المصدر جزء من الدليل)",
    "نفّذ المثال عملياً وتحقق من الناتج بخطوة التحقق",
    "أجب عن سؤال تحقق بجواب مسند إلى التعريف",
    "طبّق المفهوم على مسألة جديدة صغيرة",
    "أضف الدرس إلى الذاكرة ليُستدعى في المهام القادمة",
]


class LearningFamily(Family):
    name = "learning"
    title = "التعلم عند عدم المعرفة"
    description = ("حين يظهر مفهوم لا يعرفه: يبحث في قاعدة المعرفة المتاحة، "
                   "يبني درساً (تعريف + مثال + خطوة تحقق) من المصدر كما هو، "
                   "يخزنه في الذاكرة، ويضع خطة دراسة؛ المجهول الغائب يُعلَم "
                   "unresolved ولا يُخترع له تعريف.")
    keywords = ("i don't know", "dont know", "never heard", "teach me",
                "explain", "unknown", "learn", "لا أعرف", "لا أعلم",
                "ما هو", "ما معنى", "علمني", "لم أسمع", "تعلم", "مجهول")

    def shape_hint(self, data) -> bool:
        if not isinstance(data, dict):
            return False
        return (isinstance(data.get("knowledge_base"), list)
                or isinstance(data.get("unknown_terms"), list))

    # ------------------------------------------------------------- install
    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("LR-KB", "درس من قاعدة المعرفة",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []

        def learn_mode(c):
            return bool(c.facts.get("goal_learn")) or self.shape_hint(c.data)

        R.append(Rule(
            "LR-0", "learning",
            "مفهوم مجهول → وضع التعلم: القاعدة أولاً، ثم مصادر خارجية "
            "بعد التحقق.",
            learn_mode,
            lambda c: c.add_fact("learn_mode", "kb_first_then_verified_sources",
                                 source=f"rule:{self.name}:LR-0")))

        R.append(Rule(
            "LR-1", "learning",
            "التعريف يُنقل من القاعدة كما هو — لا إعادة صياغة تُدخل أخطاء، "
            "وما ليس في القاعدة لا يُخترع.",
            learn_mode,
            lambda c: c.add_fact("no_invention_lessons", True,
                                 source=f"rule:{self.name}:LR-1")))

        R.append(Rule(
            "LR-2", "learning",
            "الدرس يُخزَّن ويُستدعى: التعلم بلا تخزين يضيع في الجلسة التالية.",
            learn_mode,
            lambda c: c.add_fact("lessons_persisted", True,
                                 source=f"rule:{self.name}:LR-2")))
        return R

    # -------------------------------------------------------------- schema
    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data) or bool(ctx.facts.get("goal_learn"))

    def _build(self, ctx) -> Plan:
        return Plan("درس مُوثق + خطة دراسة", "LR-KB",
                    self.name, steps=[self._step])

    # ---------------------------------------------------------------- core
    def _step(self, ctx, art) -> None:
        d = ctx.data
        terms = d.get("unknown_terms") or ctx.extract_quoted()
        kb = d.get("knowledge_base") or []
        idx = {str(e.get("term", "")).lower(): e for e in kb}
        lessons = []
        for term in terms:
            entry = idx.get(str(term).lower())
            if entry is not None:
                lesson = {
                    "term": term,
                    "status": "learned",
                    "definition": entry.get("definition"),
                    "example": entry.get("example"),
                    "verify_step": entry.get(
                        "verify_step", "نفّذ المثال وتحقق من الناتج"),
                    "source": "knowledge_base",
                }
                ctx.memory.add_lesson({"term": term,
                                       "lesson": entry.get("definition"),
                                       "error_type": "unknown_term"})
                lessons.append(lesson)
            else:
                lessons.append({
                    "term": term,
                    "status": "unresolved",
                    "note": ("غير موجود في قاعدة المعرفة المتاحة — لا تخمين؛ "
                             "يلزم مصدر موثوق خارجي ثم إعادة التعلم"),
                    "next": ("ابحث في مصادر خارجية، تحقق من المصدر، ثم أضف "
                             "الدرس إلى القاعدة"),
                })
        art.answer = {
            "lessons": lessons,
            "study_plan": STUDY_PLAN,
            "stored": sum(1 for l in lessons if l["status"] == "learned"),
            "unresolved": [l["term"] for l in lessons
                           if l["status"] == "unresolved"],
        }
        art.ok = True
        ctx.add_fact("learned_terms",
                     [l["term"] for l in lessons if l["status"] == "learned"],
                     source=f"family:{self.name}:kb")
