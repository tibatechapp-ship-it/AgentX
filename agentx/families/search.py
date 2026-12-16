"""search — البحث الشامل مع سجل أدلة مقتبس حرفياً.

يفكك السؤال إلى أسئلة فرعية، يفحص كل مصدر لكل سؤال، ويستخرج أدلة =
اقتباسات حرفية من المصادر مع معرف المصدر. ما لا دليل عليه يُعلَم في
unknown ولا يُخترع أبداً (R-ANTIH-2).
"""
from __future__ import annotations

import re

from agentx.core.contracts import Family, Plan, Rule, Schema

_STOP = set(
    "the a an of to in on for is are was and or what which who whom whose "
    "does do did how why when where from with about into over under "
    "من في على عن إلى هذا هذه ذلك تلك ما هي هل ال التي الذي و أو ثم كيف "
    "لماذا متى أين ماذا هل مع بدون حول بين كل بعض".split()
)

_SENT_SPLIT = re.compile(r"(?<=[.؟!])\s+|\n+")
_TOKEN_RE = re.compile(r"[\w\u0600-\u06FF]+")


def _tokens(text: str) -> set:
    toks = set()
    for t in _TOKEN_RE.findall(text.lower()):
        if len(t) >= 3 and t not in _STOP:
            toks.add(t)
    return toks


def auto_subquestions(query: str) -> list:
    parts = [p.strip() for p in re.split(r"[؟?]\s*|\.\s+", query) if p.strip()]
    return parts or [query.strip() or query]


class SearchFamily(Family):
    name = "search"
    title = "البحث الشامل بسجل أدلة"
    description = ("بحث منهجي: تفكيك السؤال إلى أسئلة فرعية، فحص كل مصدر "
                   "لكل سؤال، استخراج أدلة اقتباس حرفي مع معرف المصدر، "
                   "وإعلان الأسئلة بلا دليل صراحة بدل اختراع إجابة.")
    keywords = ("research", "search", "sources", "evidence", "comprehensive",
                "gather", "findings", "ابحث", "بحث شامل", "المصادر",
                "الأدلة", "اجمع", "ادلة")

    def shape_hint(self, data) -> bool:
        return (isinstance(data, dict)
                and isinstance(data.get("sources"), list)
                and len(data["sources"]) > 0)

    # ------------------------------------------------------------- install
    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("SR-SYNTH", "توليف بأدلة مقتبسة",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []

        def has_sources(c):
            return self.shape_hint(c.data)

        R.append(Rule(
            "SR-0", "search",
            "مصادر مهيكلة + سؤال → تفكيك إلى أسئلة فرعية ثم فحص شامل "
            "لكل مصدر لكل سؤال فرعي.",
            has_sources,
            lambda c: c.add_fact(
                "search_input",
                {"sources": len(c.data["sources"])},
                source=f"data:{self.name}")))

        R.append(Rule(
            "SR-1", "search",
            "الشمول: كل مصدر يُفحص لكل سؤال فرعي — لا حذف مصدر بسبب "
            "الانطباع الأولي.",
            has_sources,
            lambda c: c.add_fact("exhaustive_scan", True,
                                 source=f"rule:{self.name}:SR-1")))

        R.append(Rule(
            "SR-2", "search",
            "كل دليل اقتباس حرفي من مصدر مُعرَّف بالمعرف؛ الأدلة المفقودة "
            "تُعلن unknown — لا استنتاج خارج الاقتباسات.",
            has_sources,
            lambda c: c.add_fact("quote_only_evidence", True,
                                 source=f"rule:{self.name}:SR-2")))
        return R

    # -------------------------------------------------------------- schema
    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("توليف بأدلة مقتبسة حرفياً", "SR-SYNTH",
                    self.name, steps=[self._step])

    # ---------------------------------------------------------------- core
    def _step(self, ctx, art) -> None:
        d = ctx.data
        sources = d["sources"]
        query = str(d.get("query") or ctx.text)
        subs = d.get("subquestions") or auto_subquestions(query)
        findings, unknown = [], []
        for sq in subs:
            terms = _tokens(str(sq))
            evidence = []
            for src in sources:                      # SR-1: فحص شامل
                content = str(src.get("content", ""))
                for sent in _SENT_SPLIT.split(content):
                    sent = sent.strip()
                    if not sent:
                        continue
                    score = len(terms & _tokens(sent))
                    if score > 0:
                        evidence.append({"source": src.get("id"),
                                         "quote": sent,
                                         "score": score})
            evidence.sort(key=lambda e: (-e["score"], str(e["source"])))
            evidence = evidence[:3]
            if evidence:
                conf = ("high" if evidence[0]["score"] >= max(2, len(terms))
                        else "low")
                findings.append({"subquestion": sq,
                                 "evidence": evidence,
                                 "confidence": conf})
            else:
                unknown.append(sq)                    # SR-2: لا اختراع
        art.answer = {
            "query": query[:160],
            "subquestions": [str(s) for s in subs],
            "findings": findings,
            "unknown": unknown,
            "method": ("كل دليل اقتباس حرفي من مصدر مُعرَّف بالمعرف؛ ما لا "
                       "دليل عليه يُعلَم مجهولاً — لا استنتاج خارج الاقتباسات"),
        }
        art.ok = True
        ctx.add_fact("search_unknown_count", len(unknown),
                     source=f"family:{self.name}:scan")
