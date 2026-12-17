"""resilience — قاطع الدائرة الحتمي لعزل العائلات والجسور المتعثرة.

المبدأ: عند تكرار الفشل التشغيلي (فشل تنفيذ مخطط: Artifact.ok=False)
لعائلة ما N مرة متتالية تُفتَح دائرتها (OPEN) فتُستبعد من الترشيح
مباشرة، وبعد فترة تهدئة قياسية تعود HALF_OPEN لمحاولة واحدة؛ نجاحها
يعيد الدائرة CLOSED وفشلها يعيدها OPEN فوراً.

ضمانات صارمة:
- صفر اعتماديات: المكتبة القياسية فقط.
- بلا ساعة حائط: كل الانتقالات بعدّادات صريحة (tick لكل solve) — نفس
  تسلسل الأحداث ينتج نفس الحالة ونفس snapshot بالضبط (قابل للهاش).
- الدمج نظيف واختياري: GuardedRegistry يغلّف أي FamilyRegistry بلمس
  صفر لـ engine.py المقفل (اختبار الهاش) أو contracts.py.
- الفشل المعنوي (عدم تطابق المدقق) ليس فشلاً تشغيلياً: القاطع يسجل
  نتيجة تنفيذ المخطط فقط، فلا يعاقب عائلة على مسألة صعبة.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

CLOSED, OPEN, HALF_OPEN = "closed", "open", "half_open"


@dataclass
class CircuitRecord:
    """حالة دائرة عائلة واحدة — عدّادات صريحة بلا زمن."""
    state: str = CLOSED
    consecutive_failures: int = 0
    opens: int = 0
    opened_at_tick: int = 0
    last_error: str = ""


class CircuitBreaker:
    """سجل دارات العائلات: عتبة فشل متتالية + تهدئة عددية + probe واحد."""

    def __init__(self, failure_threshold: int = 3,
                 cooldown_solves: int = 2) -> None:
        if failure_threshold < 1 or cooldown_solves < 1:
            raise ValueError("threshold و cooldown يجب أن يكونا >= 1")
        self.failure_threshold = failure_threshold
        self.cooldown_solves = cooldown_solves
        self._tick: int = 0
        self._circuits: Dict[str, CircuitRecord] = {}

    # ------------------------------------------------------------ الدفعات
    def tick(self) -> int:
        """خطوة زمنية منطقية واحدة لكل solve — تنقل المفتوحَ المهدَّأ
        إلى HALF_OPEN حتمياً."""
        self._tick += 1
        for rec in self._circuits.values():
            if rec.state == OPEN and \
                    self._tick >= rec.opened_at_tick + self.cooldown_solves:
                rec.state = HALF_OPEN
        return self._tick

    # ------------------------------------------------------------ القرار
    def allow(self, name: str) -> bool:
        """هل تدخل العائلة الترشيح في هذا solve؟"""
        rec = self._circuits.get(name)
        if rec is None:
            return True
        return rec.state in (CLOSED, HALF_OPEN)

    def state(self, name: str) -> str:
        rec = self._circuits.get(name)
        return rec.state if rec else CLOSED

    # ------------------------------------------------------------ التسجيل
    def record_success(self, name: str) -> None:
        rec = self._circuits.setdefault(name, CircuitRecord())
        rec.state = CLOSED
        rec.consecutive_failures = 0
        rec.last_error = ""

    def record_failure(self, name: str, error: str = "") -> None:
        rec = self._circuits.setdefault(name, CircuitRecord())
        rec.consecutive_failures += 1
        rec.last_error = (error or "")[:200]
        if rec.state == HALF_OPEN or \
                rec.consecutive_failures >= self.failure_threshold:
            rec.state = OPEN
            rec.opens += 1
            rec.opened_at_tick = self._tick
            rec.consecutive_failures = 0

    # ------------------------------------------------------------ الجرد
    def snapshot(self) -> Dict[str, Any]:
        """حالة قابلة للتسلسل والهاش — مفاتيح مرتبة دائماً."""
        circuits = {}
        for name in sorted(self._circuits):
            rec = self._circuits[name]
            circuits[name] = {"state": rec.state,
                              "consecutive_failures": rec.consecutive_failures,
                              "opens": rec.opens,
                              "opened_at_tick": rec.opened_at_tick,
                              "last_error": rec.last_error}
        return {"schema": "agentx-circuits/1",
                "failure_threshold": self.failure_threshold,
                "cooldown_solves": self.cooldown_solves,
                "tick": self._tick,
                "circuits": circuits}


class _GuardedPlan:
    """مخطط مُراقب: يسجل نتيجة التنفيذ في القاطع ويُرجع الناتج كما هو."""

    __slots__ = ("_inner", "_family", "_breaker")

    def __init__(self, inner: Any, family: str, breaker: CircuitBreaker) -> None:
        self._inner = inner
        self._family = family
        self._breaker = breaker

    def __getattr__(self, item: str) -> Any:
        return getattr(self._inner, item)

    def execute(self, ctx: Any) -> Any:
        art = self._inner.execute(ctx)
        if art.ok:
            self._breaker.record_success(self._family)
        else:
            self._breaker.record_failure(self._family, art.error)
        return art


class _GuardedFamily:
    """عائلة مُراقبة: ترشيحها مشروط بـ allow() ومخططاتها مُغلَّفة.

    دفاع عمقي: plans() تعيد [] أيضاً عندما تكون الدائرة مفتوحة الآن —
    فمحرك المقفل يحسب الترشيح مرة واحدة في بداية solve، وقد تُفتح الدائرة
    لاحقاً داخل الـsolve نفسه؛ الحجب هنا يضمن ألا يُنفذ مخطط جديد لعائلة
    معزولة حتى لو بقي في قائمة الترشيح القديمة.
    """

    __slots__ = ("_inner", "_breaker")

    def __init__(self, inner: Any, breaker: CircuitBreaker) -> None:
        self._inner = inner
        self._breaker = breaker

    def __getattr__(self, item: str) -> Any:
        return getattr(self._inner, item)

    def plans(self, ctx: Any) -> List[Any]:
        if not self._breaker.allow(self._inner.name):
            return []
        return [_GuardedPlan(p, self._inner.name, self._breaker)
                for p in self._inner.plans(ctx)]


class GuardedRegistry:
    """سجل مُحمي: يغلف FamilyRegistry كاملاً — الترشيح يستبعد الدوائر
    المفتوحة، وكل تنفيذ مخطط يسجل في القاطع. المحرك يراه سجلاً عادياً."""

    def __init__(self, base: Any, breaker: Optional[CircuitBreaker] = None) -> None:
        self.breaker = breaker or CircuitBreaker()
        self.families = [_GuardedFamily(f, self.breaker)
                         for f in base.families]

    def rank(self, ctx: Any):
        self.breaker.tick()
        ranked = sorted(((f, f.match(ctx)) for f in self.families),
                        key=lambda t: -t[1])
        return [(f, s) for f, s in ranked if self.breaker.allow(f.name)]

    def snapshot(self) -> Dict[str, Any]:
        return self.breaker.snapshot()
