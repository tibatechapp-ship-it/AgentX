"""bridge — جسر النموذج اللغوي الاختياري: يقترح الهدف فقط، لا يقرر.

العقد الصارم (المبدأ الحاكم 2 و3 في خطة التطوير):
1. المزود يرى قائمة العائلات المسجلة فقط، ولا يرى منطق الحل إطلاقاً.
2. القرار النهائي للمحرك المقفل: كل مرشح يُحل داخل سجل معزول يحتوي العائلة
   المقترحة وحدها، والنجاح لا يُقبل إلا من المدقق المستقل للمسألة.
3. فشل المزود أو ترشيح خاطئ = فشل نظيف بلا اختراع (لا مسار سريع يتجاوز
   بوابة الأدلة، ولا سقوط صامت إلى عائلة غير مقترحة).

المزودان:
- HeuristicProvider: معجم مرادفات ثنائي اللغة حتمي — نفس النص يعطي نفس
  الترشيح دائماً، ويعمل دون أي اعتماد خارجي.
- ZaiLLMProvider: استدعاء LLM اختياري معزول؛ أي فشل (غياب الأداة/مخرجات
  غير صالحة/عائلة غير مسجلة) يعود فارغاً بنظافة — لا يكسر المسار.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from typing import List, Optional

from agentx.core.context import strip_diacritics
from agentx.core.contracts import FamilyRegistry

BRIDGE_MATCH_FLOOR = 0.44   # >= FAMILY_SCORE_MIN(0.3) و < COMPOSITE_SCORE(0.5)


class Candidate:
    __slots__ = ("family", "score", "phrase", "provider")

    def __init__(self, family: str, score: float, phrase: str,
                 provider: str) -> None:
        self.family = family
        self.score = score
        self.phrase = phrase
        self.provider = provider

    def as_dict(self) -> dict:
        return {"family": self.family, "score": self.score,
                "phrase": self.phrase, "provider": self.provider}


class Provider:
    """واجهة المزود: يرشّح عائلات مسجلة فقط، بلا رؤية لمنطق الحل."""
    name = "provider"

    def suggest(self, text: str, registry: FamilyRegistry) -> List[Candidate]:
        raise NotImplementedError


class HeuristicProvider(Provider):
    """معجم مرادفات حتمي ثنائي اللغة: عدد العبارات الموجودة في النص = الدرجة."""
    name = "heuristic"

    LEXICON = {
        "graph": ("shortest path", "أقصر مسار", "أقصر طريق",
                  "distance between the nodes", "المسافة بين العقد",
                  "fewest hops"),
        "threads": ("shared value updates", "قيم مشتركة تتحدث",
                    "mutual exclusion", "استبعاد التداخل المتبادل",
                    "shared accumulator"),
        "formula": ("verify the identity", "تحقق من الصيغة",
                    "does the formula hold"),
        "terminal": ("scan the attached folder", "امسح المجلد المرفق",
                     "ابحث عن الرمز داخل", "look inside the fixture"),
        "git": ("merge the branches", "ادمج الفروع", "resolve the conflict"),
        "planning": ("schedule the project", "جدولة المهام",
                     "المسار الحرج", "خطة تنفيذ"),
        "reporting": ("what went wrong in the run", "أخطاء التشغيل الأخيرة",
                      "the failed checks", "المخرجات الفاشلة"),
        "reverse_engineering": ("how does this code work", "ماذا يفعل الكود",
                                "spec of the module"),
        "search": ("go through the provided material", "من المواد المرفقة",
                   "backed by quotes", "استخرج الأقوال"),
        "learning": ("give me the definitions", "شرح المصطلحات",
                     "definitions of the terms", "أوضح لي المفهوم",
                     "ما معنى", "علمني", "لا أعرف"),
        "multilang": ("what type is each snippet", "ما نوع كل مقطع",
                      "programming type of each snippet", "نوع الكود",
                      "which programming language", "which language",
                      "programming language is each"),
        "repository": ("the file tree", "شجرة الملفات", "رتب المشروع",
                       "organize the file tree"),
        "integrations": ("hook it up to", "اربطه بـ", "publish the project"),
        "data_analysis": ("descriptive indicators", "المؤشرات الوصفية",
                          "statistical profile", "الجدول الإحصائي",
                          "احسب المؤشرات"),
        "code_review": ("look over the code", "دقق في الكود",
                        "before running it", "دقق في المقتطف البرمجي",
                        "افحص قبل التنفيذ"),
        "scheduling": ("split the work between", "قسّم العمل بين",
                       "hand out the tasks", "أفرز المهام على"),
        "log_analysis": ("the events file", "رسائل النظام",
                         "ملف السجل", "دوّن ما جرى في",
                         "حلل السجلات", "log entries"),
        "text_metrics": ("the passage below", "الكلمات المكتوبة",
                         "طول الفقرة", "الفقرة التالية"),
        "doc_compare": ("spot the differences", "أوجه الاختلاف",
                        "أوجه التباين", "ما تغير بين النسختين"),
        "schema_copy": ("restructure the fields", "أعمدة الجدول الجديد",
                        "أعد بناء الحقول", "بشكل المخرجات"),
    }

    def __init__(self) -> None:
        # المعجم يُطبَّع مسبقاً (إزالة تشكيل + تطبيع حالة) ليتطابق مع النص
        # بعد تطبيعه بنفس الآلية — الشدة/التنوين لا تؤثر على الترشيح.
        self._lex = {fam: [strip_diacritics(p).lower() for p in phrases]
                     for fam, phrases in self.LEXICON.items()}

    def suggest(self, text: str, registry: FamilyRegistry) -> List[Candidate]:
        t = strip_diacritics(str(text)).lower()
        registered = {f.name for f in registry.families}
        order = {f.name: i for i, f in enumerate(registry.families)}
        out: List[Candidate] = []
        for fam, phrases in self._lex.items():
            if fam not in registered:
                continue
            hits = [p for p in phrases if p in t]
            if hits:
                out.append(Candidate(fam, float(len(hits)), hits[0],
                                     self.name))
        out.sort(key=lambda c: (-c.score, order.get(c.family, 99)))
        return out


class ZaiLLMProvider(Provider):
    """مزود LLM اختياري معزول: أي فشل يعود فارغاً بنظافة."""
    name = "zai-llm"
    BINARY = "z-ai"

    PROMPT = ("You map a user request to ONE capability family. "
              "Families: {families}. "
              "Reply with JSON only: {{\"family\": \"<name>\", "
              "\"phrase\": \"<canonical bilingual trigger phrase>\"}}. "
              "If none fits, reply {{\"family\": null}}.\n"
              "Request: {text}")

    def available(self) -> bool:
        return shutil.which(self.BINARY) is not None

    def suggest(self, text: str, registry: FamilyRegistry) -> List[Candidate]:
        if not self.available():
            return []
        fams = sorted(f.name for f in registry.families)
        prompt = self.PROMPT.format(families=", ".join(fams), text=text)
        try:
            p = subprocess.run(
                [self.BINARY, "chat", "-p", prompt], capture_output=True,
                text=True, timeout=30, check=False)
            if p.returncode != 0:
                return []
            out = p.stdout.strip()
            start, end = out.find("{"), out.rfind("}")
            if start < 0 or end <= start:
                return []
            obj = json.loads(out[start:end + 1])
            fam = obj.get("family")
            phrase = str(obj.get("phrase") or fam or "")
            if fam not in {f.name for f in registry.families}:
                return []
            return [Candidate(fam, 1.0, phrase, self.name)]
        except Exception:  # noqa: BLE001 — المعزول يفشل نظيفاً دائماً
            return []


def scoped_registry(registry: FamilyRegistry,
                    candidate: Candidate) -> FamilyRegistry:
    """سجل معزول يحتوي العائلة المرشحة وحدها مع عبارة الترشيح كباحث إضافي.

    match يرفع إلى BRIDGE_MATCH_FLOOR: قرار التوجيه للمزود، وقرار القبول
    للمحرك والمدقق — العائلة الغلط تنتج فشلاً نظيفاً بلا مخططات.
    """
    fam = next(f for f in registry.families if f.name == candidate.family)
    base_cls = type(fam)
    attrs = {
        "keywords": tuple(base_cls.keywords) + (candidate.phrase,),
        "match": lambda self, ctx: max(BRIDGE_MATCH_FLOOR,
                                       base_cls.match(self, ctx)),
    }
    wrapped = type("Bridged_" + base_cls.name, (base_cls,), attrs)()
    scoped = FamilyRegistry()
    scoped.register(wrapped)
    return scoped


class Bridge:
    """جسر المستخدم ↔ المحرك: ترشيح ثم حل معزول ثم تحقق مستقل."""

    def __init__(self, provider: Optional[Provider] = None,
                 top_k: int = 2) -> None:
        self.provider = provider or HeuristicProvider()
        self.top_k = top_k

    def route(self, text: str, registry: FamilyRegistry) -> List[Candidate]:
        return self.provider.suggest(text, registry)[:self.top_k]

    def solve(self, problem: dict, engine, provider: Provider = None):
        """يعيد (Solution|None, routing_record) — بلا أي سقوط صامت."""
        prov = provider or self.provider
        candidates = prov.suggest(str(problem.get("text", "")),
                                  engine.registry)[:self.top_k]
        record = {
            "provider": prov.name,
            "candidates": [c.as_dict() for c in candidates],
            "tried": [],
            "success": False,
        }
        if not candidates:
            record["reason"] = "no_candidate"
            return None, record
        from agentx.core.engine import ReasoningEngine
        for cand in candidates:
            sub = ReasoningEngine(registry=scoped_registry(
                engine.registry, cand),
                memory=engine.memory, metrics=engine.metrics)
            sol = sub.solve(problem)
            record["tried"].append({
                "family": cand.family,
                "success": sol.success,
                "attempts": len(sol.attempts),
                "family_used": sol.family or "",
            })
            if sol.success:
                record["success"] = True
                return sol, record
        record["reason"] = "all_candidates_rejected"
        return None, record
