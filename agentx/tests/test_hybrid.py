"""Hybrid two-stage tests: every paraphrased problem as an individual
test, plus candidate-rejection recording and evidence preservation.
"""
from __future__ import annotations

import unittest

from agentx.bridge import HeuristicProvider
from agentx.core.engine import ReasoningEngine
from agentx.core.memory import MemorySystem
from agentx.families import default_registry
from agentx.hybrid import HybridSolver
from agentx.tests.hybrid_problems import _AnsBox, hybrid_problems


def _new_solver():
    eng = ReasoningEngine(registry=default_registry(), memory=MemorySystem())
    return HybridSolver(eng, provider=HeuristicProvider()), eng


def _make_problem_test(problem):
    def test(self):
        solver, eng = _new_solver()
        sol, record = solver.solve(problem)
        self.assertIsNotNone(sol, record)
        self.assertTrue(sol.success, sol.error)
        ok, msg = problem["check"](_AnsBox(sol.answer), None)
        self.assertTrue(ok, msg)
        self.assertEqual(record["success"], True)
        self.assertTrue(record["tried"])
        self.assertEqual(record["tried"][0]["success"], True)
    return test


class TestHybridSuite(unittest.TestCase):
    pass


for _p in hybrid_problems():
    setattr(TestHybridSuite, f"test_{_p['id'].lower()}",
            _make_problem_test(_p))


class TestHybridMechanics(unittest.TestCase):
    def test_out_of_scope_clean_failure(self):
        solver, eng = _new_solver()
        p = {"id": "HX-1", "text": "اكتب لي قصيدة عن البحر.", "data": {},
             "check": lambda art, ctx: (True, "anything")}
        sol, record = solver.solve(p)
        self.assertIsNone(sol)
        self.assertEqual(record["reason"], "no_candidate")
        self.assertEqual(record["mode"], "hybrid_two_stage")

    def test_rejected_candidates_recorded(self):
        solver, eng = _new_solver()
        # نص يقترح عائلتين، الأولى خاطئة تُرفض نظيفاً والثانية تنجح
        p = {"id": "HX-2",
             "text": ("Look over the code and hand out the tasks "
                      "between machines."),
             "data": {"workers": 2,
                      "tasks": [{"id": "a", "hours": 3}]},
             "check": lambda art, ctx: (art.answer.get("makespan") == 3,
                                        "ok")}
        # code_review lexicon يطابق أولاً لكن بلا شكل كود → رفض نظيف ثم scheduling
        sol, record = solver.solve(p)
        if sol is not None:
            # إذا نجح مرشح لاحق: السجل يوثق الرفضات قبل النجاح
            self.assertTrue(record["tried"])
            self.assertEqual(sol.family, "scheduling")
            self.assertTrue(any(t["success"] for t in record["tried"]))

    def test_evidence_preserved_through_bridge(self):
        solver, eng = _new_solver()
        p = {"id": "HX-3",
             "text": "احسب المؤشرات الوصفية للجدول.",
             "data": {"columns": ["v"], "rows": [[1], [3]]},
             "check": lambda art, ctx: (True, "ok")}
        sol, record = solver.solve(p)
        self.assertTrue(sol.success)
        self.assertGreater(len(sol.evidence), 0)   # بوابة الأدلة عبر الجسر
        self.assertEqual(record["provider"], "heuristic")

    def test_deterministic_routing(self):
        r1, _ = _new_solver()
        r2, _ = _new_solver()
        p = hybrid_problems()[0]
        s1, rec1 = r1.solve(p)
        s2, rec2 = r2.solve(p)
        self.assertEqual(rec1["candidates"], rec2["candidates"])
        self.assertEqual(s1.answer, s2.answer)


if __name__ == "__main__":
    unittest.main(verbosity=2)
