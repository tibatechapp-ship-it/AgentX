"""text_metrics — قياسات نصية حتمية بتعريفات موثقة.

التعريفات مثبتة ولا تقبل التأويل: الكلمة = تطابق \\w+، الجملة = مقطع
ينتهي بـ . ! ? ؟ (متتالياتها قاطعة واحدة)، الأحرف = غير الفراغات،
متوسط طول الكلمة مقرب لرقمين. المدخل نفسه → الناتج نفسه دائماً.
"""
from __future__ import annotations

import re

from agentx.core.contracts import Family, Plan, Rule, Schema

_WORD_RE = re.compile(r"\w+", re.UNICODE)
_SENT_RE = re.compile(r"[.!?؟]+|\Z")


class TextMetricsFamily(Family):
    name = "text_metrics"
    title = "المقاييس النصية"
    description = ("Deterministic text metrics with pinned definitions: "
                   "words = \\w+ matches, sentences = segments ending in "
                   ". ! ? ؟, chars = non-whitespace, avg word length "
                   "rounded to 2 decimals; same input always yields the "
                   "same answer.")
    keywords = ("text metrics", "word count", "count the words",
                "sentence count", "unique words", "readability",
                "how many words", "إحصاءات النص", "عدد الكلمات",
                "كم كلمة", "عدد الجمل", "مقاييس النص", "الكلمات الفريدة",
                "حلل النص")

    def shape_hint(self, data) -> bool:
        return isinstance(data, dict) and isinstance(data.get("text"), str) \
            and len(data["text"]) > 0

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("TM-COUNT", "قياسات نصية موثقة التعريفات",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []
        cond = lambda c: self.shape_hint(c.data)  # noqa: E731

        R.append(Rule(
            "TM-0", "text_metrics",
            "نص للقياس → تعريفات مثبتة (كلمة/جملة/حرف) تكتب في الإجابة "
            "كما هي؛ لا تعريف ضمني يتغير بين المهام.",
            cond,
            lambda c: c.add_fact("metric_definitions", "pinned",
                                 source=f"rule:{self.name}:TM-0")))

        R.append(Rule(
            "TM-1", "text_metrics",
            "القياس حتمي: نفس النص يعطي نفس الأرقام في كل تشغيل، والتقريب "
            "لرقمين معلن.",
            cond,
            lambda c: c.add_fact("deterministic_metrics", True,
                                 source=f"rule:{self.name}:TM-1")))
        return R

    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("قياسات نصية", "TM-COUNT", self.name, steps=[self._step])

    def _step(self, ctx, art) -> None:
        text = ctx.data["text"]
        words = _WORD_RE.findall(text)
        sentences = [s for s in _SENT_RE.split(text)
                     if s.strip()]
        chars = len(re.sub(r"\s", "", text))
        avg_len = (round(sum(len(w) for w in words) / len(words), 2)
                   if words else 0.0)
        art.answer = {
            "words": len(words),
            "unique_words": len({w.lower() for w in words}),
            "sentences": len(sentences),
            "chars": chars,
            "avg_word_length": avg_len,
            "definitions": {
                "word": "\\w+",
                "sentence": "segment ending in . ! ? ؟",
                "chars": "non-whitespace",
            },
        }
        art.ok = True
        ctx.add_fact("measured_text_chars", chars,
                     source=f"family:{self.name}:data")
        ctx.add_fact("measured_words", len(words),
                     source=f"family:{self.name}:data")
