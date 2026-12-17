"""Unit tests — قاطع الدائرة الحتمي (v1.1.0): العزل والتهدئة والشفافية."""
from __future__ import annotations

import hashlib
import json
import unittest

from agentx.core.contracts import Family, Plan, Schema
from agentx.core.engine import ReasoningEngine
from agentx.core.memory import MemorySystem
from agentx.core.resilience import (CircuitBreaker, GuardedRegistry,
                                    HALF_OPEN, OPEN)
from agentx.families import default_registry


class ScriptedFamily(Family):
    """عائلة اصطناعية: سلوك مبرمج (fail/ok) لقياس القاطع حتمياً."""
    name = "flaky"
    title = "عائلة القياس"
    keywords = ("boom", "blast")

    def __init__(self, n_schemas: int = 1):
        self.n_schemas = n_schemas
        super().__init__()

    def install(self):
        self._calls = 0
        n = getattr(self, "n_schemas", 1)

        def step(c, art):
            self._calls += 1
            script = self.script
            outcome = script[min(self._calls - 1, len(script) - 1)]
            if outcome == "fail":
                raise RuntimeError("scripted fail")
            art.ok = True
            art.answer = {"n": self._calls}

        self.schemas = [Schema(f"FLK-{i}", "scripted plan",
                               build=lambda c, i=i: Plan(
                                   f"flk-{i}", f"FLK-{i}", self.name,
                                   [step]))
                        for i in range(1, n + 1)]

    def shape_hint(self, data):
        return isinstance(data, dict) and data.get("flaky") is True


def _boom_problem(pid="CB-1"):
    def check(art, ctx):
        return False, "boom problem never verifies"
    return {"id": pid, "text": "boom blast now", "data": {},
            "check": check}


def _guarded(script, threshold=3, cooldown=2):
    fam = ScriptedFamily()
    fam.script = script
    breaker = CircuitBreaker(failure_threshold=threshold,
                             cooldown_solves=cooldown)
    reg = GuardedRegistry(default_registry(), breaker)
    reg.families.append(_wrap(fam, breaker))
    eng = ReasoningEngine(registry=reg, memory=MemorySystem())
    return eng, breaker, fam


class _Wrap:
    """غلاف خفيف يجعل العائلة الاصطناعية عضواً في السجل المحمي — بمرآة
    حارس حدود التنفيذ نفسه (حجب المخططات عندما تكون الدائرة مفتوحة)."""
    def __init__(self, inner, breaker):
        self._inner, self._breaker = inner, breaker

    def __getattr__(self, item):
        return getattr(self._inner, item)

    def plans(self, ctx):
        from agentx.core.resilience import _GuardedPlan
        if not self._breaker.allow(self._inner.name):
            return []
        return [_GuardedPlan(p, self._inner.name, self._breaker)
                for p in self._inner.plans(ctx)]


def _wrap(inner, breaker):
    return _Wrap(inner, breaker)


def _sha(obj) -> str:
    return hashlib.sha256(json.dumps(
        obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class TestCircuitBreaker(unittest.TestCase):
    def test_opens_after_threshold(self):
        eng, breaker, fam = _guarded(["fail", "fail", "fail"])
        for _ in range(3):
            eng.solve(_boom_problem())
        self.assertEqual(breaker.state("flaky"), OPEN)
        snap = breaker.snapshot()
        self.assertEqual(snap["circuits"]["flaky"]["opens"], 1)

    def test_cooldown_then_probe_success_closes(self):
        eng, breaker, fam = _guarded(["fail", "fail", "fail", "ok"])
        for _ in range(3):
            eng.solve(_boom_problem())
        self.assertEqual(breaker.state("flaky"), OPEN)
        # تهدئة عدّية: solve كامل مستبعد بلا تسجيل جديد
        eng.solve(_boom_problem())
        self.assertEqual(breaker.state("flaky"), OPEN)
        # انتهاء التهدئة: probe ناجح داخل نفس solve → CLOSED
        eng.solve(_boom_problem())
        self.assertEqual(breaker.state("flaky"), "closed")
        # الحالة الوسيطة half_open تُراقَب مباشرة عبر tick قبل أي probe:
        b2 = CircuitBreaker(failure_threshold=3, cooldown_solves=2)
        for _ in range(3):
            b2.record_failure("x")
        b2.tick()
        self.assertEqual(b2.state("x"), OPEN)
        b2.tick()
        self.assertEqual(b2.state("x"), HALF_OPEN)

    def test_probe_failure_reopens(self):
        eng, breaker, fam = _guarded(["fail", "fail", "fail", "fail"])
        for _ in range(3):
            eng.solve(_boom_problem())
        opens0 = breaker.snapshot()["circuits"]["flaky"]["opens"]
        eng.solve(_boom_problem())   # تهدئة 1
        eng.solve(_boom_problem())   # تهدئة 2 → half_open
        eng.solve(_boom_problem())   # probe يفشل → open ثانية
        snap = breaker.snapshot()["circuits"]["flaky"]
        self.assertEqual(snap["state"], OPEN)
        self.assertEqual(snap["opens"], opens0 + 1)

    def test_snapshot_deterministic(self):
        def drive(b):
            b.tick()
            b.record_failure("x")
            b.record_failure("x")
            b.record_failure("x")
            b.tick()
            b.tick()
        b1, b2 = CircuitBreaker(), CircuitBreaker()
        drive(b1)
        drive(b2)
        self.assertEqual(_sha(b1.snapshot()), _sha(b2.snapshot()))
        self.assertEqual(b1.snapshot()["circuits"]["x"]["state"], HALF_OPEN)

    def test_guarded_registry_transparent_on_real_problem(self):
        from agentx.tests.problems import build_p02
        plain = ReasoningEngine(registry=default_registry(),
                                memory=MemorySystem())
        reg = GuardedRegistry(default_registry(), CircuitBreaker())
        eng = ReasoningEngine(registry=reg, memory=MemorySystem())
        s_plain = plain.solve(build_p02())
        s_guarded = eng.solve(build_p02())
        self.assertTrue(s_plain.success, s_plain.error)
        self.assertTrue(s_guarded.success, s_guarded.error)
        # الشفافية الكاملة: نفس العائلة ونفس المخطط مع وبدون القاطع
        self.assertEqual((s_plain.family, s_plain.schema),
                         (s_guarded.family, s_guarded.schema))
        self.assertEqual(reg.breaker.state(s_guarded.family), "closed")

    def test_threshold_and_cooldown_validated(self):
        with self.assertRaises(ValueError):
            CircuitBreaker(failure_threshold=0)
        with self.assertRaises(ValueError):
            CircuitBreaker(cooldown_solves=0)

    def test_open_circuit_blocks_plans_mid_solve(self):
        """v1.2.0 C3: فتح الدائرة داخل solve واحد يحجب المخططات اللاحقة
        للعائلة المعزولة حتى لو بقي اسمها في ترشيح بداية الـsolve."""
        fam = ScriptedFamily(n_schemas=3)
        fam.script = ["fail"]
        breaker = CircuitBreaker(failure_threshold=2, cooldown_solves=2)
        reg = GuardedRegistry(default_registry(), breaker)
        reg.families.append(_Wrap(fam, breaker))
        eng = ReasoningEngine(registry=reg, memory=MemorySystem())
        sol = eng.solve(_boom_problem("CB-MID"))
        self.assertEqual(breaker.state("flaky"), OPEN)
        # فشلان فقط وصل التنفيذ: المخطط الثالث حُجب بعد فتح الدائرة
        self.assertEqual(fam._calls, 2)
        self.assertFalse(sol.success)

    def test_guarded_family_plans_empty_when_open(self):
        """v1.2.0 C3: _GuardedFamily نفسها تعيد [] على دائرة مفتوحة."""
        from agentx.core.context import TaskContext
        from agentx.core.resilience import _GuardedFamily
        breaker = CircuitBreaker(failure_threshold=2, cooldown_solves=2)
        fam = ScriptedFamily()
        fam.script = ["fail"]
        gf = _GuardedFamily(fam, breaker)
        ctx = TaskContext({"id": "CB-G", "text": "boom blast",
                           "data": {}}, [], MemorySystem(), None)
        self.assertEqual(len(gf.plans(ctx)), 1)     # closed → عادية
        breaker.record_failure("flaky")
        breaker.record_failure("flaky")
        self.assertEqual(gf.plans(ctx), [])         # open → حجب حدودي
        self.assertEqual(breaker.state("flaky"), OPEN)


if __name__ == "__main__":
    unittest.main(verbosity=2)
