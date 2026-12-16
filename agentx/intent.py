"""intent — بروتوكول النية الموحد (المهمة 4 من خطة البناء).

كل طلب يدخل من هذه الوحدة وحدها بعد الدمج: النص الحر يُطبَّع (إزالة
تشكيل، تطبيع حالة)، ثم يرشَّح عبر الجسر الحتمي داخل النطاق المسجل:

- status="matched": نية مهيكلة (العائلة، عبارة الاستثارة، الدرجة، اللغة).
- status="unknown": إعلان المجهول المنهجي + أقرب ثلاث قدرات مسجلة —
  لا رفض صامت ولا اجتهاد خارج السجل.

النية لا تحل شيئاً: الحل يبقى للمحرك المقفل والمدقق المستقل (عقد
LLM-Modulo). الوحدة طبقة التقاط وتوجيه فقط، وهي نقطة الإحلال الوحيدة
التي يسمح بها CoALA بين الجسر المعجمي وأي مولد مستقبلي.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from agentx.bridge import Bridge, Candidate, HeuristicProvider
from agentx.core.context import detect_task_language
from agentx.families import default_registry

# عتبة الالتقاط داخل النطاق: عبارة استثارة واحدة على الأقل من المعجم
# الحتمي (الدرجة = عدد العبارات الموثوقة الموجودة في النص).
MATCH_THRESHOLD = 1.0
TOP_K_ALTERNATIVES = 3

LANG_NAMES = {"ar": "عربية", "en": "English", "mixed": "مختلطة"}


@dataclass
class Intent:
    """النية المهيكلة — مخرج الوحدة الوحيد لكل طلب."""
    text: str
    lang: str
    status: str                      # "matched" | "unknown"
    family: str = ""
    family_title: str = ""
    score: float = 0.0
    trigger_phrase: str = ""
    provider: str = ""
    alternatives: List[Dict[str, Any]] = field(default_factory=list)
    reason: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "lang": self.lang,
            "family": self.family,
            "family_title": self.family_title,
            "score": self.score,
            "trigger_phrase": self.trigger_phrase,
            "provider": self.provider,
            "alternatives": self.alternatives,
            "reason": self.reason,
        }


def parse_intent(text: str, registry=None,
                 bridge: Optional[Bridge] = None) -> Intent:
    """نقطة الدخول الموحدة: نص حر → نية مهيكلة أو إعلان مجهول مسبّب.

    alternatives تحمل أقرب ثلاث قدرات مسجلة دائماً (مرتبة حسب الدرجة
    الحتمية) — في الحالتين matched وunknown — لتوجيه المستخدم داخل
    النطاق بدل تركه عند حدّه.
    """
    registry = registry if registry is not None else default_registry()
    bridge = bridge or Bridge(provider=HeuristicProvider(), top_k=1)
    text = str(text or "")
    lang = detect_task_language(text)
    # القائمة الكاملة الحتمية (بلا قص top_k): أساس أقرب ثلاث قدرات
    provider = bridge.provider
    ranked = provider.suggest(text, registry)
    chosen = ranked[0] if ranked and ranked[0].score >= MATCH_THRESHOLD \
        else None
    alts = [{
        "family": c.family,
        "score": c.score,
        "trigger_phrase": c.phrase,
    } for c in ranked[:TOP_K_ALTERNATIVES]]
    if chosen is not None:
        title = ""
        for f in registry.families:
            if f.name == chosen.family:
                title = f.title
                break
        return Intent(text=text, lang=lang, status="matched",
                      family=chosen.family, family_title=title,
                      score=chosen.score, trigger_phrase=chosen.phrase,
                      provider=provider.name, alternatives=alts,
                      reason="lexicon trigger phrase matched")
    return Intent(text=text, lang=lang, status="unknown", family="",
                  family_title="", score=ranked[0].score if ranked else 0.0,
                  trigger_phrase=ranked[0].phrase if ranked else "",
                  provider=provider.name, alternatives=alts,
                  reason="no registered trigger phrase reached the "
                         "threshold — declared unknown, no invention")


def intent_summary(intents: List[Intent]) -> Dict[str, Any]:
    """ملخص مجموعة نوايا: التغطية ومعدل إعلان المجهول الصحيح."""
    total = len(intents)
    matched = sum(1 for i in intents if i.status == "matched")
    unknown = total - matched
    return {
        "total": total,
        "matched": matched,
        "unknown": unknown,
        "match_rate": round(100 * matched / total, 1) if total else 0.0,
        "languages": {LANG_NAMES.get(i.lang, i.lang):
                      sum(1 for x in intents if x.lang == i.lang)
                      for i in intents},
    }
