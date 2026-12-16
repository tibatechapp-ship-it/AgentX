"""Roadmap-expansion tests: 7 new families, quad-lingual goals, bridge,
observability, DSL. Method count target: bring the suite past 60 tests
(the Phase 4 KPI) while pinning every acceptance criterion.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from agentx.bridge import (Bridge, Candidate, HeuristicProvider,
                           ZaiLLMProvider, scoped_registry)
from agentx.core.context import TaskContext, detect_task_language
from agentx.core.engine import ReasoningEngine
from agentx.core.memory import MemorySystem
from agentx.dsl import family_from_spec, validate_spec
from agentx.families import default_registry
from agentx.observability import TRACE_SCHEMA, TraceRecorder
from agentx.rules.base_rules import build_base_rules


def _new_engine():
    return ReasoningEngine(registry=default_registry(), memory=MemorySystem())


ENGINE_PATH = (Path(__file__).resolve().parents[1] / "core" / "engine.py")


def _engine_hash() -> str:
    return hashlib.sha256(ENGINE_PATH.read_bytes()).hexdigest()


# ------------------------------------------------------------- families
_FAMILY_CASES = {
    "data_analysis": {
        "ar": ("احسب إحصاءات الجدول المرفق: المتوسط والأدنى والأقصى لكل عمود.",
               {"columns": ["x", "v"], "rows": [["a", 1], ["b", 3]]},
               lambda ans: ans["per_column"]["v"]["mean"] == 2.0),
        "en": ("Give the statistics for the table: average, min and max.",
               {"columns": ["n"], "rows": [[5], [7]]},
               lambda ans: ans["per_column"]["n"]["mean"] == 6.0),
        "neg_data": {"rows": "not a table"},
    },
    "code_review": {
        "ar": ("راجع الكود المرفق واذكر مشاكل الكود.",
               {"code": "def f():\n    print(1)\n"},
               lambda ans: ans["counts"].get("print_call") == 1),
        "en": ("Review this code for issues.",
               {"code": "def f(x={}):\n    return x\n"},
               lambda ans: ans["counts"].get("mutable_default") == 1),
        "neg_data": {"code": 123},
    },
    "scheduling": {
        "ar": ("وزع المهام على 2 عامل.",
               {"workers": 2,
                "tasks": [{"id": "a", "hours": 5}, {"id": "b", "hours": 3},
                          {"id": "c", "hours": 4}]},
               lambda ans: ans["makespan"] == 7),
        "en": ("Assign the tasks to 3 workers.",
               {"workers": 3, "tasks": [{"id": "a", "hours": 9}]},
               lambda ans: ans["makespan"] == 9),
        "neg_data": {"workers": 0, "tasks": "not-a-list"},
    },
    "log_analysis": {
        "ar": ("حلل السجلات المرفقة.",
               {"logs": ["ERROR db down", "INFO db up"]},
               lambda ans: ans["by_level"]["ERROR"] == 1),
        "en": ("Analyze the logs below.",
               {"logs": ["WARN api slow"]},
               lambda ans: ans["by_level"]["WARN"] == 1),
        "neg_data": {"logs": "not a list"},
    },
    "text_metrics": {
        "ar": ("كم كلمة في النص المرفق؟",
               {"text": "دليل أولاً. اختراع أبداً!"},
               lambda ans: ans["words"] == 4),
        "en": ("How many words in the text?",
               {"text": "One two three."},
               lambda ans: ans["words"] == 3),
        "neg_data": {"text": ""},
    },
    "doc_compare": {
        "ar": ("قارن بين الإعدادين واذكر الاختلافات.",
               {"doc_a": {"a": 1, "b": 2}, "doc_b": {"a": 1, "c": 3}},
               lambda ans: (ans["added"] == ["c"] and
                            ans["removed"] == ["b"])),
        "en": ("Compare the configs.",
               {"doc_a": {"k": 1}, "doc_b": {"k": 2}},
               lambda ans: ans["changed"] == ["k"]),
        "neg_data": {"doc_a": {"a": 1}, "doc_b": "not a dict"},
    },
    "schema_copy": {
        "ar": ("حوّل المخطط مع إعادة تسمية الحقول.",
               {"schema": {"fields": [{"name": "n", "type": "int"}]},
                "renames": {"n": "id"}},
               lambda ans: ans["fields"][0]["name"] == "id"),
        "en": ("Transform the schema per the mapping.",
               {"schema": {"fields": [{"name": "a", "type": "str"}]},
                "type_map": {"str": "text"}},
               lambda ans: ans["fields"][0]["type"] == "text"),
        "neg_data": {"schema": {"fields": []}},
    },
}


class TestNewFamilies(unittest.TestCase):
    def _solve_case(self, fam, lang):
        text, data, verify = _FAMILY_CASES[fam][lang]
        eng = _new_engine()
        p = {"id": f"EXP-{fam}-{lang}", "text": text, "data": data,
             "check": lambda art, ctx: (verify(art.answer), "verified")}
        sol = eng.solve(p)
        return sol


def _make_lang_test(fam, lang):
    def test(self):
        sol = self._solve_case(fam, lang)
        self.assertTrue(sol.success, sol.error)
        self.assertEqual(sol.family, fam)
        verify = _FAMILY_CASES[fam][lang][2]
        self.assertTrue(verify(sol.answer))
    return test


def _make_neg_test(fam):
    def test(self):
        text, _, _ = _FAMILY_CASES[fam]["ar"]
        eng = _new_engine()
        p = {"id": f"NEG-{fam}", "text": text,
             "data": _FAMILY_CASES[fam]["neg_data"],
             "check": lambda art, ctx: (False, "must not pass")}
        sol = eng.solve(p)
        self.assertFalse(sol.success)
        self.assertEqual(len(sol.attempts), 0)   # clean failure, no guessing
        self.assertEqual(sol.evidence, [])
    return test


def _make_evidence_test(fam):
    def test(self):
        sol = self._solve_case(fam, "en")
        self.assertTrue(sol.success, sol.error)
        self.assertGreaterEqual(len(sol.evidence), 5)
        sources = {e["source"] for e in sol.evidence}
        self.assertTrue(any(s.startswith(("text", "data", "family", "rule:"))
                            for s in sources))
    return test


for _fam in _FAMILY_CASES:
    setattr(TestNewFamilies, f"test_{_fam}_ar", _make_lang_test(_fam, "ar"))
    setattr(TestNewFamilies, f"test_{_fam}_en", _make_lang_test(_fam, "en"))
    setattr(TestNewFamilies, f"test_{_fam}_clean_fail",
            _make_neg_test(_fam))
    setattr(TestNewFamilies, f"test_{_fam}_evidence",
            _make_evidence_test(_fam))


# -------------------------------------------------------- quad-lingual
class TestQuadLingual(unittest.TestCase):
    def test_detect_fr_es(self):
        self.assertEqual(detect_task_language(
            "Planifie le projet avec les dépendances et les jalons."), "fr")
        self.assertEqual(detect_task_language(
            "Planifica el proyecto con las dependencias y los hitos."), "es")
        self.assertEqual(detect_task_language("Plan the project."), "en")
        self.assertEqual(detect_task_language("خطّط تنفيذ المشروع."), "ar")

    def test_fr_es_goals_fire(self):
        rules = build_base_rules()
        ctx_fr = TaskContext({"id": "X",
                              "text": "Trace le chemin le plus court de A à D.",
                              "data": {}}, rules, MemorySystem())
        ctx_es = TaskContext({"id": "X",
                              "text": "Encuentra el camino más corto de A a D.",
                              "data": {}}, rules, MemorySystem())
        self.assertTrue(ctx_fr.facts.get("goal_shortest"))
        self.assertTrue(ctx_es.facts.get("goal_shortest"))

    def test_same_task_four_languages_same_family(self):
        tasks = [{"id": "A", "hours": 4, "deps": []},
                 {"id": "B", "hours": 6, "deps": ["A"]}]
        data = {"tasks": tasks, "capacity_hours_per_day": 8}
        texts = {
            "ar": "خطّط تنفيذ المشروع بالتبعيات واذكر المسار الحرج.",
            "en": "Plan the project with the dependencies and the critical path.",
            "fr": "Planifie le projet avec les dépendances.",
            "es": "Planifica el proyecto con las dependencias.",
        }
        eng = _new_engine()
        for lang, text in texts.items():
            with self.subTest(lang=lang):
                p = {"id": f"QUAD-{lang}", "text": text, "data": data,
                     "check": lambda art, ctx: (art.answer.get("order"),
                                                "plan")}
                sol = eng.solve(p)
                self.assertTrue(sol.success, f"{lang}: {sol.error}")
                self.assertEqual(sol.family, "planning")


# -------------------------------------------------------------- bridge
class TestBridge(unittest.TestCase):
    def test_routing_accuracy_acceptance(self):
        from agentx.tests.bridge_eval import run_bridge_eval
        report = run_bridge_eval(verbose=False)
        self.assertGreaterEqual(report["correct"], report["accept_min"])
        self.assertEqual(report["correct"], report["total"])

    def test_no_candidate_is_clean_failure(self):
        eng = _new_engine()
        bridge = Bridge()
        p = {"id": "X1", "text": "اكتب لي قصيدة عن البحر.", "data": {},
             "check": lambda art, ctx: (True, "anything")}
        sol, record = bridge.solve(p, eng)
        self.assertIsNone(sol)
        self.assertEqual(record["reason"], "no_candidate")
        self.assertEqual(record["candidates"], [])

    def test_llm_provider_isolated_graceful(self):
        prov = ZaiLLMProvider()
        cands = prov.suggest("any text", default_registry())
        self.assertIsInstance(cands, list)   # [] أو مرشح واحد — لا انهيار

    def test_scoped_registry_single_family(self):
        eng = _new_engine()
        cand = Candidate("data_analysis", 1.0, "المؤشرات الوصفية",
                         "heuristic")
        scoped = scoped_registry(eng.registry, cand)
        self.assertEqual(len(scoped.families), 1)
        self.assertEqual(scoped.families[0].name, "data_analysis")

    def test_engine_hash_unchanged_after_bridge(self):
        before = _engine_hash()
        eng = _new_engine()
        bridge = Bridge()
        p = {"id": "H-BR", "text": "احسب المؤشرات الوصفية للجدول.",
             "data": {"columns": ["v"], "rows": [[2], [4]]},
             "check": lambda art, ctx: (art.answer["per_column"]["v"]
                                        ["mean"] == 3.0, "ok")}
        sol, record = bridge.solve(p, eng)
        self.assertTrue(sol.success, sol.error)
        self.assertEqual(_engine_hash(), before)


# ------------------------------------------------------- observability
class TestObservability(unittest.TestCase):
    REQUIRED_FIELDS = {"schema", "problem_id", "task_language",
                       "family_ranking", "suggestion", "success", "family",
                       "schema_id", "rounds", "attempts", "evidence_count",
                       "elapsed_ms", "engine_version", "timestamp_utc"}

    def _recorder(self):
        eng = _new_engine()
        return TraceRecorder(eng, provider=HeuristicProvider())

    def _problem(self):
        return {"id": "TR-1", "text": "حلل السجلات المرفقة.",
                "data": {"logs": ["ERROR db down", "INFO db up"]},
                "check": lambda art, ctx: (True, "ok")}

    def test_trace_fields_complete(self):
        rec = self._recorder()
        obs = rec.observe(self._problem())
        self.assertEqual(obs["schema"], TRACE_SCHEMA)
        self.assertTrue(self.REQUIRED_FIELDS <= set(obs))
        self.assertTrue(obs["success"])
        self.assertEqual(obs["family"], "log_analysis")
        self.assertGreater(obs["evidence_count"], 0)
        self.assertTrue(obs["suggestion"]["candidates"])

    def test_trace_jsonl_written(self):
        rec = self._recorder()
        rec.observe(self._problem())
        with tempfile.TemporaryDirectory() as d:
            path = rec.write_jsonl(f"{d}/trace.jsonl")
            lines = [json.loads(x) for x in
                     Path(path).read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["problem_id"], "TR-1")

    def test_trace_ranking_deterministic(self):
        rec1, rec2 = self._recorder(), self._recorder()
        o1 = rec1.observe(self._problem())
        o2 = rec2.observe(self._problem())
        self.assertEqual(o1["family_ranking"], o2["family_ranking"])
        self.assertEqual(o1["task_language"], o2["task_language"])

    def test_trace_summary(self):
        rec = self._recorder()
        rec.observe(self._problem())
        s = rec.summary()
        self.assertEqual((s["solves"], s["passed"]), (1, 1))


# ------------------------------------------------------------------ dsl
class TestDsl(unittest.TestCase):
    SPEC = {"schema": "agentx-family-spec/1", "name": "word_bucket",
            "title": "كلمات فريدة",
            "keywords": {"en": ["unique tokens"], "ar": ["كلمات فريدة"]},
            "input": {"key": "content", "type": "str"},
            "pipeline": ["lines", "nonempty", "unique"],
            "answer_key": "unique_lines"}

    def test_spec_validation_rejects_bad(self):
        bad = dict(self.SPEC)
        bad["pipeline"] = ["not_an_op"]
        errs = validate_spec(bad)
        self.assertTrue(any("unknown op" in e for e in errs))
        self.assertTrue(validate_spec({"schema": "wrong"}))

    def test_spec_family_solves_at_runtime(self):
        before = _engine_hash()
        fam = family_from_spec(self.SPEC)
        eng = ReasoningEngine(registry=default_registry().register(fam),
                              memory=MemorySystem())
        p = {"id": "DSL-1", "text": "ما الكلمات الفريدة في المرفق؟",
             "data": {"content": "b\n\na\nb\n"},
             "check": lambda art, ctx: (art.answer["unique_lines"] ==
                                        ["a", "b"], "ok")}
        sol = eng.solve(p)
        self.assertTrue(sol.success, sol.error)
        self.assertEqual(sol.family, "word_bucket")
        self.assertEqual(_engine_hash(), before)   # open-closed, locked core

    def test_invalid_spec_raises(self):
        with self.assertRaises(ValueError):
            family_from_spec({"schema": "agentx-family-spec/1",
                              "name": "x"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
