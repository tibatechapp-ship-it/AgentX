"""doc_compare — مقارنة حتمية بين وثيقتين مفاتيح/قيم.

التصنيف: added (في B لا في A) / removed (في A لا في B) / changed
(في كلتاهما بقيمة مختلفة). مقارنة القيم بعد توحيد تمثيل JSON حتى تتكافأ
الأنواع المكافئة، والقوائم الناتجة مرتبة بالمفتاح — لا عشوائية.
"""
from __future__ import annotations

import json

from agentx.core.contracts import Family, Plan, Rule, Schema


def _norm(v) -> str:
    return json.dumps(v, sort_keys=True, ensure_ascii=False, default=str)


class DocCompareFamily(Family):
    name = "doc_compare"
    title = "مقارنة الوثائق والإعدادات"
    description = ("Deterministic comparison of two key/value documents: "
                   "added (in B only), removed (in A only), changed (both "
                   "with different values after JSON-normalization); lists "
                   "sorted by key for reproducibility.")
    keywords = ("compare the documents", "compare the two documents",
                "differences between", "what changed", "diff the",
                "document diff", "compare the configs",
                "قارن بين", "قارن الوثيقتين", "الاختلافات بين",
                "ما الذي تغير", "ما الذي اختلف", "قارن الإعدادين")

    def shape_hint(self, data) -> bool:
        return (isinstance(data, dict)
                and isinstance(data.get("doc_a"), dict)
                and isinstance(data.get("doc_b"), dict))

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("DC-DIFF", "تصنيف الاختلافات بالمفتاح",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []
        cond = lambda c: self.shape_hint(c.data)  # noqa: E731

        R.append(Rule(
            "DC-0", "doc_compare",
            "وثيقتان مفاتيح/قيم → تصنيف ثلاثي (added/removed/changed) "
            "مقارنة القيم بعد توحيد تمثيل JSON.",
            cond,
            lambda c: c.add_fact("compare_mode", "key_value_normalized",
                                 source=f"rule:{self.name}:DC-0")))

        R.append(Rule(
            "DC-1", "doc_compare",
            "المفاتيح المشتركة المتطابقة قيمةً لا تظهر في أي قائمة؛ القوائم "
            "مرتبة بالمفتاح لتطابق الإجابة عبر التشغيلات.",
            cond,
            lambda c: c.add_fact("diff_sorted", "by_key",
                                 source=f"rule:{self.name}:DC-1")))
        return R

    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("تصنيف الاختلافات", "DC-DIFF", self.name,
                    steps=[self._step])

    def _step(self, ctx, art) -> None:
        a: dict = ctx.data["doc_a"]
        b: dict = ctx.data["doc_b"]
        ka, kb = set(a), set(b)
        added = sorted(kb - ka)
        removed = sorted(ka - kb)
        changed = sorted(k for k in ka & kb if _norm(a[k]) != _norm(b[k]))
        art.answer = {
            "added": added,
            "removed": removed,
            "changed": changed,
            "unchanged": sorted(k for k in ka & kb
                                if _norm(a[k]) == _norm(b[k])),
        }
        art.ok = True
        ctx.add_fact("compared_keys_a", sorted(map(str, ka)),
                     source=f"family:{self.name}:data")
        ctx.add_fact("compared_keys_b", sorted(map(str, kb)),
                     source=f"family:{self.name}:data")
