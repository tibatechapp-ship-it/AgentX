"""hybrid — نمط المرحلتين: توليد عصبي/استدلالي للمرشحات ثم تحقق حتمي.

النموذج/المعجم يقترح قائمة عائلات مرشحة مرتبة، والمحرك المقفل يجرب كل
مرشح داخل سجل معزول، والمدقق المستقل يقبل الإجابة الصحيحة منها فقط.
كل إجابة مقبولة تحمل سلسلة أدلة كاملة، وكل مرشح مرفوض مسجل بسبب رفضه —
لا يوجد مسار يتجاوز بوابة الأدلة ولا اختيار نهائي خارج المحرك.
"""
from __future__ import annotations

from typing import Optional

from agentx.bridge import Bridge, Provider


class HybridSolver:
    """توليد مرشحات → حل معزول لكل مرشح → قبول المُحقَّق فقط."""

    def __init__(self, engine, provider: Optional[Provider] = None,
                 top_k: int = 2) -> None:
        self.engine = engine
        self.bridge = Bridge(provider=provider, top_k=top_k)

    def solve(self, problem: dict, provider=None):
        """يعيد (Solution|None, record).

        record يحمل: النية الموحدة، المزود، كل المرشحات بدرجاتها، كل ما
        جُرب وسبب رفضه، وسبب النهاية (no_candidate /
        all_candidates_rejected).
        """
        from agentx.intent import parse_intent
        intent = parse_intent(str(problem.get("text", "")),
                              registry=self.engine.registry,
                              bridge=self.bridge)
        prov = provider or self.bridge.provider
        sol, record = self.bridge.solve(problem, self.engine,
                                        provider=prov)
        record["intent"] = intent.as_dict()
        record["mode"] = "hybrid_two_stage"
        if sol is None:
            record["reason"] = (record.get("reason")
                                or "all_candidates_rejected")
        return sol, record
