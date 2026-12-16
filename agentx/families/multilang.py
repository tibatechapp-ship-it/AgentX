"""multilang — تعدد اللغات: لغات بشرية ولغات برمجة.

يكشف لغة المهمة (عربية/إنجليزية/مزيج) ولغة كل مقطع كود بالبصمات النحوية
لا بالامتداد، ويطبّع أهداف المهمة عبر جدول ثنائي اللغة — نفس الهدف بأي
لغة يعطي نفس الحقائق الكانونية (R-BIL-1).
"""
from __future__ import annotations

import re

from agentx.core.contracts import Family, Plan, Rule, Schema
from agentx.core.context import detect_task_language

FINGERPRINTS = [
    ("python", [r"\bdef\s+\w+\s*\(", r"^\s*import\s+\w+", r"^\s*from\s+\w+\s+import",
                r"\bprint\s*\(", r"f\"[^\"']*{", r"f'[^']*{"]),
    ("javascript", [r"\bfunction\s+\w+\s*\(", r"\b(const|let)\s+\w+", r"=>",
                    r"console\.log", r"require\("]),
    ("go", [r"\bfunc\s+\w+\s*\(", r"\bpackage\s+\w+", r"fmt\.\w+", r":="]),
    ("java", [r"\bpublic\s+class\b", r"System\.out\.println",
              r"\bstatic\s+void\s+main\b"]),
    ("c", [r"#include\s*<", r"\bprintf\s*\(", r"\bint\s+main\s*\("]),
    ("rust", [r"\bfn\s+\w+\s*\(", r"println!", r"\blet\s+mut\b"]),
    ("sql", [r"\bselect\b[\s\S]*\bfrom\b", r"\binsert\s+into\b"]),
    ("shell", [r"^#!/bin/(ba)?sh", r"\becho\s+\$", r"\bfor\s+\w+\s+in\b"]),
]

GLOSSARY = {
    "shortest path": "أقصر مسار",
    "topological order": "الترتيب الطوبولوجي",
    "critical path": "المسار الحرج",
    "error review": "مراجعة الأخطاء",
    "reverse engineering": "الهندسة العكسية",
    "evidence": "أدلة",
    "repository": "مستودع",
    "threads": "خيوط",
    "verify": "تحقق",
}


def detect_code_language(code: str) -> str:
    best, best_score = "unknown", 0
    for lang, pats in FINGERPRINTS:
        score = sum(1 for p in pats
                    if re.search(p, code, re.M | re.I))
        if score > best_score:
            best, best_score = lang, score
    return best if best_score > 0 else "unknown"


class MultilangFamily(Family):
    name = "multilang"
    title = "تعدد اللغات (بشرية وبرمجية)"
    description = ("يكشف لغة المهمة ولغة كل مقطع كود بالبصمات النحوية، "
                   "ويطبّع الأهداف عبر جدول ثنائي اللغة — المهمة بالعربية "
                   "أو الإنجليزية تعطي نفس الأهداف الكانونية ونفس مسار الحل.")
    keywords = ("language", "programming language", "detect the language",
                "snippet", "glossary", "لغة", "أي لغة", "اكتشف اللغة",
                "ما لغة", "بصمات", "مقطع كود", "ترجمة")

    def shape_hint(self, data) -> bool:
        return (isinstance(data, dict)
                and isinstance(data.get("snippets"), list)
                and len(data["snippets"]) > 0
                and all(isinstance(s, dict) and "code" in s
                        for s in data["snippets"]))

    # ------------------------------------------------------------- install
    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("ML-DETECT", "بصمات نحوية + تطبيع الأهداف",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []

        def detect_mode(c):
            return (bool(c.facts.get("goal_multilang_detect"))
                    or self.shape_hint(c.data))

        R.append(Rule(
            "ML-0", "multilang",
            "لغة الكود تُكتشف بالبصمات النحوية لا بالامتداد ولا بالاسم.",
            detect_mode,
            lambda c: c.add_fact("code_language_mode", "syntax_fingerprints",
                                 source=f"rule:{self.name}:ML-0")))

        R.append(Rule(
            "ML-1", "multilang",
            "نفس الهدف بأي لغة → نفس الحقائق الكانونية (جدول ثنائي اللغة "
            "موحّد) — لا فرق في المسار بين العربية والإنجليزية.",
            lambda c: True,
            lambda c: c.add_fact("goals_language_normalized", True,
                                 source=f"rule:{self.name}:ML-1")))
        return R

    # -------------------------------------------------------------- schema
    def _applicable(self, ctx) -> bool:
        return (bool(ctx.facts.get("goal_multilang_detect"))
                or self.shape_hint(ctx.data))

    def _build(self, ctx) -> Plan:
        return Plan("كشف اللغات وتطبيع الأهداف", "ML-DETECT",
                    self.name, steps=[self._step])

    # ---------------------------------------------------------------- core
    def _step(self, ctx, art) -> None:
        snippets = ctx.data.get("snippets") or []
        langs = {}
        for s in snippets:
            langs[str(s.get("id"))] = detect_code_language(
                str(s.get("code", "")))
        art.answer = {
            "languages": langs,
            "task_language": ctx.task_language,
            "normalized_goals": sorted(
                k for k in ctx.ledger if k.startswith("goal_")),
            "glossary": GLOSSARY,
            "method": ("البصمات النحوية مرتبة بالأولوية؛ الكشف بالتطابق "
                       "العددي لا بالامتداد"),
        }
        art.ok = True
        ctx.add_fact("detected_languages", langs,
                     source=f"family:{self.name}:fingerprints")
