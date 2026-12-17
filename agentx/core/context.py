"""Task context: bilingual goal extraction with provenance + exec utilities.

The bilingual layer is central: goals are extracted once from Arabic OR
English (or mixed) task text into canonical facts with evidence quotes, so
every family works identically in both languages (R-BIL-1).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Dict, List, Optional

from agentx.core.contracts import FactLedger

_AR_RE = re.compile(r"[\u0600-\u06FF]")
_DIACRITICS_RE = re.compile(r"[\u064B-\u0652\u0670\u0640]")

# bilingual goal table: (fact, EN, AR, FR, ES patterns) — quad-lingual since
# the roadmap Phase 4: same canonical goal in any of the four languages.
GOALS = [
    ("goal_shortest",
     r"shortest|fewest|cheapest|lowest cost|minimum hops",
     r"أقصر مسار|أقصر طريق|أقل تكلفة",
     r"chemin le plus court|plus court chemin|distance la plus courte",
     r"camino más corto|ruta más corta|camino de menor coste"),
    ("goal_topo",
     r"topological|valid order|execution order|build order|prerequisite|can finish",
     r"الترتيب الصحيح|ترتيب التنفيذ|الترتيب الطوبولوجي|أي مهمة تسبق",
     r"ordre (de )?(valide|exécution|topologique)|ordre des tâches|prérequis",
     r"orden (topológico|válido|de ejecución)|orden de las tareas|prerrequisitos?"),
    ("goal_cycle",
     r"cycle|cyclic",
     r"دورة|دورات|حلقة|حلقات",
     r"\bcycles?\b|cyclic|boucle",
     r"ciclos?|bucle"),
    ("goal_count",
     r"how many|count|occurrences|appears",
     r"كم مرة|عدد مرات|احسب عدد|تظهر",
     r"combien (de fois|d'occurrences|de mots|de lignes)|compter les",
     r"cuántas veces|cuántas? veces|cuenta las?|contar las?"),
    ("goal_topk",
     r"most frequent|frequent words|top[- ]?\d+",
     r"الأكثر تكرارا|أكثر الكلمات|الأكثر ظهورا",
     r"les plus fréquents?|plus fréquente?s?|mots les plus",
     r"las? más frecuente?s?|palabras más (frecuentes|usadas)"),
    ("goal_threads",
     r"thread|concurrent|concurrency|race|lock|mutex|producer|consumer|parallel",
     r"خيوط|التزامن|تنافس|قفل|منتج ومستهلك|بالتوازي",
     r"threads?|concurrence|verrou|producteur|en parallèle",
     r"hilos|concurrencia|cerrojo|productor|en paralelo"),
    ("goal_verify",
     r"verify|identity|prove|equals? for all|true for all|holds for",
     r"تحقق|هل تساوي|أثبت|صحيحة لكل|تنطبق",
     r"vérifie(r)? que|prouve(r)?|est-ce vrai pour",
     r"verifica(r)? que|demuestra|es verdad para"),
    ("goal_simplify",
     r"simplify",
     r"بسط|اختصار الصيغة",
     r"simplifie(r)?",
     r"simplifica(r)?"),
    ("goal_git",
     r"\bgit\b|merge|branch|conflict|commit",
     r"دمج|فرع|تعارض|إرسال التغييرات",
     r"\bgit\b|fusionner|branche|conflit|commit",
     r"\bgit\b|fusionar|rama|conflicto|commit"),
    ("goal_plan",
     r"project plan|schedule|critical path|milestones?|task dependencies|organize the project|execution plan|plan the project",
     r"خطط تنفيذ|خطة تنفيذ|مسار حرج|جدولة المهام|ترتيب المهام|التبعيات|تبعيات المشروع|تنظيم المشروع|خطة المشروع",
     r"planifier le projet|plan d'exécution|chemin critique|jalons?|dépendances des tâches",
     r"planificar el proyecto|plan de ejecución|ruta crítica|hitos?|dependencias de las tareas"),
    ("goal_report",
     r"\breport\b|summarize|summary of|write a report",
     r"تقرير|لخص|اكتب تقرير|تجميع النتائج",
     r"rapport|résume(r)?|synthèse de|rédiger un rapport",
     r"informe|resume(r)?|resumen de|redactar un informe"),
    ("goal_review_errors",
     r"review (the )?(errors|failures)|error review|fix plan|debug plan",
     r"مراجعة الأخطاء|راجع الأخطاء|خطة إصلاح|أخطاء الفحص|إصلاح الأخطاء",
     r"revue des (erreurs|échecs)|plan de correction|revoir les erreurs",
     r"revisi[oó]n de (los )?errores|plan de correcci[oó]n|revisar los errores"),
    ("goal_reverse",
     r"reverse[- ]?engineer|understand this code|analyze (this|the) code|how does this (code|module) work|spec of",
     r"هندسة عكسية|فهم الكود|حلل الكود|ماذا يفعل هذا الكود|مواصفات الكود",
     r"rétro-ingénierie|comprendre ce code|analyser le code|que fait ce code",
     r"ingeniería inversa|entender (este|el) código|analizar el código|qué hace este código"),
    ("goal_search",
     r"research|comprehensive search|search the sources|gather evidence|sources below|from the sources",
     r"ابحث|بحث شامل|اجمع الأدلة|المصادر التالية|من المصادر",
     r"recherche approfondie|rassemble les preuves|sources ci-dessous|cherche dans les sources",
     r"búsqueda exhaustiva|reúne la evidencia|las fuentes|busca en las fuentes"),
    ("goal_learn",
     r"i don'?t know|never heard|teach me|explain .* to me|what is",
     r"لا أعرف|لا أعلم|ما هو|ما معنى|علمني|لم أسمع",
     r"je ne sais pas|explique[- ]moi|qu'?est-ce que|enseigne[- ]moi",
     r"no sé qué es|explícame|qué es|enséñame"),
    ("goal_multilang_detect",
     r"which (programming )?language|detect the language|identify the language|language is each",
     r"أي لغة برمجة|اكتشف اللغة|حدد لغة|ما لغة",
     r"quel langage|détecte le langage|identifie le langage|langage de chaque",
     r"qué lenguaje|detecta el lenguaje|identifica el lenguaje|lenguaje de cada"),
    ("goal_repo_audit",
     r"audit the (repo|repository)|repo layout|structure of the (repo|repository)|organize the repo|repo tree",
     r"هيكل المستودع|رتب المستودع|تنظيم المستودع|بنية المشروع|فحص المستودع",
     r"structure du (repo|dépôt)|audite le (repo|dépôt)|organise le (repo|dépôt)",
     r"estructura del (repo|repositorio)|audita el (repo|repositorio)|organiza el (repo|repositorio)"),
    ("goal_integrations",
     r"connect .* to|integrations?|publish to|deploy to|\bgithub\b|\bvercel\b|\bcanva\b",
     r"اربط|نشر على|نشره|تكامل",
     r"connecte à|intégrations?|publier sur|déployer sur|\bgithub\b|\bvercel\b|\bcanva\b",
     r"conecta (a|con)|integraciones?|publicar en|desplegar en|\bgithub\b|\bvercel\b|\bcanva\b"),
]

_NEG_GUARD_EN = r"\b(no|without|not|negative)\s[a-z ]{0,14}$"
_NEG_GUARD_AR = r"(?:بدون|لا يوجد|لا توجد|لا يحتوي على|سلبي)\s*[\u0600-\u06FF ]{0,16}$"


def strip_diacritics(text: str) -> str:
    """Remove Arabic diacritics so keyword matching is shadda/tanwin-proof."""
    return _DIACRITICS_RE.sub("", text or "")


def detect_task_language(text: str) -> str:
    ar = len(_AR_RE.findall(text or ""))
    letters = len(re.findall(r"[A-Za-z\u0600-\u06FF]", text or "")) or 1
    en = letters - ar
    has_ar = ar / letters > 0.15
    has_en = en / letters > 0.15
    t = text or ""
    # French/Spanish detection (quad-lingual goal table): strong markers
    # first, then function-word votes; neutral texts fall back to ar/en.
    es_marks = len(re.findall(r"[ñ¿¡áíóú]", t, re.I))
    fr_marks = len(re.findall(r"[çèùêâôîû]", t, re.I))
    es_words = len(re.findall(
        r"\b(el|los|las|una|para|con|qué|más|cada|entre)\b", t, re.I))
    fr_words = len(re.findall(
        r"\b(le|les|des|du|une|je|est|dans|pour|nous|chaque|entre)\b",
        t, re.I))
    es_score = es_marks * 2 + es_words
    fr_score = fr_marks * 2 + fr_words
    if es_score >= 2 and es_score > fr_score:
        return "es"
    if fr_score >= 2 and fr_score > es_score:
        return "fr"
    if has_ar and has_en:
        return "mixed"
    return "ar" if has_ar else "en"


class TaskContext:
    """Everything the reasoner knows while solving one task — bilingual."""

    def __init__(self, problem: Dict[str, Any], base_rules: list,
                 memory, metrics=None) -> None:
        self.problem = problem
        self.text = strip_diacritics(str(problem.get("text", "")))
        self.data = problem.get("data") or {}
        self.base_rules = base_rules
        self.memory = memory
        self.metrics = metrics
        self.ledger = FactLedger()
        self.facts = self.ledger          # dict-like access (get / contains)
        self.artifacts: Dict[str, Any] = {}
        self.family_hits: Dict[str, Dict[str, Any]] = {}
        self.fired: set = set()
        self.trace: List[str] = []
        self.task_language = detect_task_language(self.text)
        self._extract_goals()
        self._extract_numbers()
        for rule in base_rules:
            if rule.id in self.fired:
                continue
            try:
                if rule.condition(self):
                    self.log(f"[rule:{rule.id}] {rule.statement[:72]}")
                    rule.effect(self)
                    self.fired.add(rule.id)
            except Exception as exc:  # noqa: BLE001
                self.log(f"[rule:{rule.id}] error: {exc}")

    # ---------------------------------------------------- facts (bilingual)
    def _extract_goals(self) -> None:
        t = self.text.lower()
        for key, *pattern_groups in GOALS:
            en_pats, ar_pats, fr_pats, es_pats = pattern_groups
            ev = []
            for pats, source_text in ((en_pats, t), (fr_pats, t),
                                      (es_pats, t), (ar_pats, self.text)):
                for m in re.finditer(pats, source_text):
                    if key == "goal_cycle":
                        window = 30 if pats is ar_pats else 24
                        before = source_text[max(0, m.start() - window):m.start()]
                        after = source_text[m.end():m.end() + 8]
                        guard = (_NEG_GUARD_AR if pats is ar_pats
                                 else _NEG_GUARD_EN)
                        if (re.search(guard, before)
                                or after.startswith("-free")):
                            continue
                    ev.append(m.group(0))
            if ev:
                self.add_fact(key, True, source="text",
                              evidence="; ".join(dict.fromkeys(ev))[:120])
        self.add_fact("task_language", self.task_language, source="text")

    def _extract_numbers(self) -> None:
        nums = [int(n) for n in
                re.findall(r"(?<![\w.])(\d{1,9})(?![\w.])", self.text)]
        self.add_fact("numbers_in_text", nums, source="text")

    # --------------------------------------------------------- fact access
    def add_fact(self, key: str, value: Any, source: str = "derived",
                 evidence: Optional[str] = None) -> None:
        self.ledger.add(key, value, source=source, evidence=evidence)

    def note_family_hit(self, name: str, keywords: list,
                        pos: Optional[int],
                        positions: Optional[Dict[str, int]] = None) -> None:
        prev = self.family_hits.get(name)
        if prev is None:
            self.family_hits[name] = {"keywords": list(keywords), "pos": pos,
                                      "positions": dict(positions or {})}
        else:
            prev["keywords"] = sorted(set(prev["keywords"]) | set(keywords))
            if positions:
                prev.setdefault("positions", {}).update(positions)
            if pos is not None:
                prev["pos"] = pos if prev["pos"] is None else min(prev["pos"], pos)

    def log(self, msg: str) -> None:
        self.trace.append(str(msg))

    # ----------------------------------------------------------- extraction
    def extract_quoted(self) -> List[str]:
        return (re.findall(r"'([^']+)'", self.text)
                + re.findall(r'"([^"]+)"', self.text))

    # ------------------------------------------------------------ execution
    def run_shell(self, cmd: str, cwd: Optional[str] = None,
                  timeout: int = 30):
        # حدود التنفيذ تُفحص حتى مع cwd=None (v1.2.0 C4): المجلد الموروث
        # من العملية يخضع لـ allowed_roots إن ضُبطت، لا يعبرها بصمت.
        if cwd is not None:
            rp = os.path.realpath(cwd)
            home = os.path.expanduser("~")
            if rp == "/" or rp == home:
                return 126, "", (f"refused: shell cwd escapes the workspace "
                                 f"({rp}) — declare a fixture_root inside "
                                 f"a working directory")
        else:
            rp = os.path.realpath(os.getcwd())
        allowed = (self.data or {}).get("allowed_roots")
        if allowed:
            ok = any(
                rp == os.path.realpath(a)
                or rp.startswith(os.path.realpath(a) + os.sep)
                for a in allowed)
            if not ok:
                return 126, "", ("refused: cwd outside allowed_roots "
                                 f"({rp})")
        try:
            p = subprocess.run(["bash", "-c", cmd], cwd=cwd,
                               capture_output=True, text=True, timeout=timeout)
            return p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired:
            return 124, "", "timeout"

    def run_python(self, code: str, timeout: int = 25):
        d = tempfile.mkdtemp(prefix="agentx_run_")
        path = os.path.join(d, "gen.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(code)
        try:
            try:
                p = subprocess.run([sys.executable, path], capture_output=True,
                                   text=True, timeout=timeout, cwd=d)
                rc, out, err = p.returncode, p.stdout, p.stderr
            except subprocess.TimeoutExpired:
                rc, out, err = 124, "", "timeout"
            return rc, out, err, path
        finally:
            shutil.rmtree(d, ignore_errors=True)
