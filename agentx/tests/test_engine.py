"""Engine-level unittests proving the required capabilities:

- bilingual task comprehension (AR/EN same canonical path),
- anti-hallucination (provenance required, unknown not invented),
- self-review loop (diagnose -> retry with a different schema),
- open-closed extension with a LOCKED engine core (hash-checked),
- honest integrations, planning/search/multilang correctness.
"""
from __future__ import annotations

import hashlib
import shutil
import unittest
from pathlib import Path

from agentx.core.context import TaskContext, detect_task_language
from agentx.core.contracts import FactLedger
from agentx.core.engine import ReasoningEngine
from agentx.core.memory import MemorySystem
from agentx.families import default_registry
from agentx.families.multilang import detect_code_language
from agentx.rules.base_rules import build_base_rules
from agentx.tests import baseline
from agentx.tests.problems import (build_p05, build_p06, build_v02,
                                   visible_problems)


def _new_engine():
    return ReasoningEngine(registry=default_registry(),
                           memory=MemorySystem())


class TestBilingual(unittest.TestCase):
    def test_same_task_ar_en_same_path(self):
        eng = _new_engine()
        edges = [["A", "B"], ["B", "C"], ["C", "D"]]
        queries = [{"src": "A", "dst": "D"}]
        from agentx.tests.problems import _bfs_dist
        gt = {f"{q['src']}->{q['dst']}":
              _bfs_dist(edges, q["src"]).get(q["dst"], -1)
              for q in queries}

        def bil_check(art, ctx):
            ans = art.answer
            if not isinstance(ans, dict) or ans != gt:
                return False, f"answer {ans} != {gt}"
            return True, f"bilingual path verified: {ans}"

        en = {"id": "BIL-EN",
              "text": "Find the shortest path distance for the query.",
              "data": {"nodes": ["A", "B", "C", "D"], "edges": edges,
                       "queries": queries},
              "check": bil_check}
        ar = {"id": "BIL-AR",
              "text": "ابحث عن أقصر مسار من A إلى D في الشبكة المرفقة.",
              "data": {"nodes": ["A", "B", "C", "D"], "edges": edges,
                       "queries": queries},
              "check": bil_check}
        s_en = eng.solve(en)
        s_ar = eng.solve(ar)
        self.assertTrue(s_en.success, s_en.error)
        self.assertTrue(s_ar.success, s_ar.error)
        self.assertEqual(s_en.family, "graph")
        self.assertEqual(s_ar.family, "graph")
        self.assertEqual(s_en.schema, s_ar.schema)
        self.assertEqual(s_en.answer, s_ar.answer)

    def test_diacritics_do_not_break_matching(self):
        # shadda/tanwin in the Arabic text must not affect goal extraction
        rules = build_base_rules()
        ctx = TaskContext({"id": "X", "text": "خطّط تنفيذ المشروع بالتبعيات.",
                           "data": {}}, rules, MemorySystem())
        self.assertTrue(ctx.facts.get("goal_plan"))
        self.assertEqual(detect_task_language("خطّط تنفيذ المشروع."), "ar")
        self.assertEqual(detect_task_language("Plan the project."), "en")

    def test_negation_guard(self):
        rules = build_base_rules()
        ctx = TaskContext({"id": "X",
                           "text": ("لا توجد دورات في الرسم، ابحث عن أقصر "
                                    "مسار من A إلى D."),
                           "data": {}}, rules, MemorySystem())
        self.assertTrue(ctx.facts.get("goal_shortest"))
        self.assertIsNone(ctx.facts.get("goal_cycle"))


class TestAntiHallucination(unittest.TestCase):
    def test_provenance_required(self):
        led = FactLedger()
        with self.assertRaises(ValueError):
            led.add("x", 1, source="")
        led.add("x", 1, source="data")
        self.assertEqual(led.provenance()[0]["source"], "data")

    def test_unknown_term_not_invented(self):
        eng = _new_engine()
        p = build_p06()
        sol = eng.solve(p)
        self.assertTrue(sol.success, sol.error)
        lessons = {l["term"]: l for l in sol.answer["lessons"]}
        self.assertEqual(lessons["A*"]["status"], "unresolved")
        self.assertEqual(lessons["Dijkstra"]["definition"],
                         p["data"]["knowledge_base"][0]["definition"])
        self.assertGreater(len(sol.evidence), 0)

    def test_search_quotes_verbatim_only(self):
        eng = _new_engine()
        sol = eng.solve(build_p05())
        self.assertTrue(sol.success, sol.error)
        srcmap = {s["id"]: s["content"] for s in
                  build_p05()["data"]["sources"]}
        for f in sol.answer["findings"]:
            for e in f["evidence"]:
                self.assertIn(e["quote"], srcmap[e["source"]])


class TestSelfReview(unittest.TestCase):
    def _composite_fallback_problem(self):
        from agentx.tests.problems import _schedule_gt
        tasks = [
            {"id": "A", "hours": 4, "priority": 1, "deps": []},
            {"id": "B", "hours": 6, "priority": 1, "deps": ["A"]},
            {"id": "C", "hours": 3, "priority": 2, "deps": ["A"]},
            {"id": "D", "hours": 5, "priority": 1, "deps": ["B", "C"]},
        ]
        gt = _schedule_gt(tasks, 8)

        def _valid_topo_local(order, tasks):
            if sorted(order) != sorted(t["id"] for t in tasks):
                return False
            pos = {t: i for i, t in enumerate(order)}
            return all(pos.get(d, 10 ** 9) < pos[t["id"]]
                       for t in tasks for d in t.get("deps", []))

        def check(art, ctx):
            ans = art.answer or {}
            plan = ans.get("planning", ans)
            if not _valid_topo_local(plan.get("order", []), tasks):
                return False, "no valid plan"
            if plan.get("earliest_start") != gt["es"]:
                return False, "es mismatch"
            return True, "composite fell back to single-family planning"

        return {"id": "SR-1",
                "text": ("أولا خطّط تنفيذ المشروع بالتبعيات التالية، ثم "
                         "اكتب تقريراً يراجع أخطاء الفحص."),
                "data": {"tasks": tasks, "capacity_hours_per_day": 8},
                "check": check}

    def _pipeline_fallback_problem(self):
        from agentx.tests.problems import _top_words, term2_fixture
        root = term2_fixture()
        gt = _top_words(root, ["log"], 2, fold=True)

        def check(art, ctx):
            top = (art.answer or {}).get("top") or []
            if top != gt:
                return False, f"top {top} != {gt}"
            return True, "walker fallback verified"

        return {"id": "SR-2",
                "text": ("ما الكلمتان الأكثر تكرارا في المجلد المرفق مع "
                         "تجاهل حالة الأحرف؟"),
                "data": {"fixture_root": root, "top_k": 2, "fold": True},
                "check": check}

    def test_retry_with_different_schema(self):
        eng = _new_engine()
        sol = eng.solve(self._composite_fallback_problem())
        self.assertTrue(sol.success, sol.error)
        self.assertGreaterEqual(len(sol.attempts), 2)
        self.assertEqual(sol.attempts[0]["family"], "composite")
        self.assertEqual(sol.attempts[-1]["family"], "planning")
        self.assertTrue(eng.memory.lessons)   # diagnosis stored as a lesson

    def test_retry_pipeline_to_walker(self):
        eng = _new_engine()
        sol = eng.solve(self._pipeline_fallback_problem())
        self.assertTrue(sol.success, sol.error)
        self.assertGreaterEqual(len(sol.attempts), 2)
        self.assertEqual(sol.attempts[0]["schema"], "TRM-PIPE")
        self.assertEqual(sol.attempts[-1]["schema"], "TRM-WALK")

    def test_prior_learning_reorders_plans(self):
        eng = _new_engine()
        eng.solve(self._pipeline_fallback_problem())
        prior_pipe = eng.memory.schema_prior("terminal", "TRM-PIPE")
        prior_walk = eng.memory.schema_prior("terminal", "TRM-WALK")
        self.assertLess(prior_pipe, prior_walk)


class TestOpenClosedExtension(unittest.TestCase):
    def test_new_family_post_lock(self):
        engine_path = Path(ReasoningEngine.__module__.replace(".", "/") +
                           ".py")
        # robust path: locate engine.py relative to this file
        engine_path = (Path(__file__).resolve().parents[1] / "core"
                       / "engine.py")
        sha_before = hashlib.sha256(engine_path.read_bytes()).hexdigest()

        from agentx.core.contracts import Family, Plan, Schema

        class PalindromeFamily(Family):
            name = "palindrome"
            title = "فحص المتناظرات"
            keywords = ("palindrome", "متماثلة")

            def install(self):
                def applicable(c):
                    return isinstance(c.data.get("word"), str)

                def step(c, art):
                    w = c.data["word"]
                    art.answer = {"word": w,
                                  "is_palindrome": w == w[::-1]}
                    art.ok = True

                self.schemas = [Schema("PAL-1", "palindrome check",
                                       applicable=applicable,
                                       build=lambda c: Plan(
                                           "pal", "PAL-1", self.name,
                                           [step]))]

            def shape_hint(self, data):
                return isinstance(data, dict) \
                    and isinstance(data.get("word"), str)

        eng = ReasoningEngine(registry=default_registry()
                              .register(PalindromeFamily()),
                              memory=MemorySystem())
        p = {"id": "NEW-1", "text": "Is the word 'level' a palindrome?",
             "data": {"word": "level"},
             "check": lambda art, ctx: (art.answer == {"word": "level",
                                                       "is_palindrome": True},
                                        "palindrome solved")}
        sol = eng.solve(p)
        self.assertTrue(sol.success, sol.error)
        self.assertEqual(sol.family, "palindrome")
        sha_after = hashlib.sha256(engine_path.read_bytes()).hexdigest()
        self.assertEqual(sha_before, sha_after, "engine core changed!")


class TestPlumbing(unittest.TestCase):
    def test_planning_ground_truth_v02(self):
        eng = _new_engine()
        sol = eng.solve(build_v02())
        self.assertTrue(sol.success, sol.error)

    def test_multilang_snippets(self):
        self.assertEqual(detect_code_language(
            "def f(x):\n    return x\nprint(f(1))\n"), "python")
        self.assertEqual(detect_code_language(
            'fn main() { println!("hi"); }\n'), "rust")
        self.assertEqual(detect_code_language(
            "public class A { public static void main(String[] a) "
            "{ System.out.println(1); } }\n"), "java")

    def test_integrations_honest_availability(self):
        eng = _new_engine()
        p = {"id": "INT-1",
             "text": "اربط المشروع بـ github ونشره على vercel.",
             "data": {"targets": ["github", "vercel"], "task_name": "demo"},
             "check": lambda art, ctx: (
                 all("actions" in a for a in art.answer["adapters"]),
                 "plans built")}
        sol = eng.solve(p)
        self.assertTrue(sol.success, sol.error)
        for ad in sol.answer["adapters"]:
            expected = bool(ad["binary"]) \
                and shutil.which(ad["binary"]) is not None
            self.assertEqual(ad["available"], expected)

    def test_baseline_breaks_contracts(self):
        for pid in ("P03", "P05", "P06", "P13"):
            p = next(x for x in visible_problems() if x["id"] == pid)
            art = __import__("agentx.core.contracts", fromlist=["Artifact"]) \
                .Artifact()
            art.answer = baseline.solve(p)
            art.ok = True
            ok, msg = p["check"](art, None)
            self.assertFalse(ok, f"baseline unexpectedly passes {pid}: {msg}")

    def test_all_visible_pass(self):
        eng = _new_engine()
        for p in visible_problems():
            with self.subTest(problem=p["id"]):
                sol = eng.solve(p)
                self.assertTrue(sol.success,
                                f"{p['id']} failed: {sol.error}\n"
                                f"{chr(10).join(sol.trace[-5:])}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
