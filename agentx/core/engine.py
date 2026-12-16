"""Reasoning engine — LOCKED FILE. Orchestrates generic contracts only.

solve = rank families -> forward-chain rules -> select plan (memory priors)
      -> execute -> independent check -> self-review loop (diagnose, retry
      with a different plan) -> evidence gate (anti-hallucination) -> memory
      + metrics.

EXTENSION POLICY: new capabilities are new Families registered in
families/__init__.py. This file never changes for new capabilities
(proved by the hash test in tests/test_engine.py).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from agentx.core.contracts import CompositePlan
from agentx.core.context import TaskContext
from agentx.core.memory import MemorySystem
from agentx.core.metrics import Metrics


@dataclass
class Solution:
    success: bool = False
    problem_id: str = "?"
    family: Optional[str] = None
    schema: Optional[str] = None
    answer: Any = None
    attempts: List[Dict[str, Any]] = field(default_factory=list)
    trace: List[str] = field(default_factory=list)
    evidence: List[Dict[str, str]] = field(default_factory=list)
    error: str = ""
    elapsed: float = 0.0
    rounds: int = 0


class ReasoningEngine:
    VERSION = "1.0.0"
    FAMILY_SCORE_MIN = 0.3
    COMPOSITE_SCORE = 0.5
    MAX_ROUNDS = 3

    def __init__(self, registry=None, memory: MemorySystem = None,
                 metrics: Metrics = None) -> None:
        from agentx.rules.base_rules import build_base_rules
        self.registry = registry
        self.memory = memory or MemorySystem()
        self.metrics = metrics or Metrics()
        self.base_rules = build_base_rules()

    # ------------------------------------------------------------- solving
    def solve(self, problem: Dict[str, Any],
              time_budget: float = 120.0) -> Solution:
        t0 = time.time()
        pid = problem.get("id", "?")
        ctx = TaskContext(problem, self.base_rules, self.memory, self.metrics)
        ranked = self.registry.rank(ctx)
        ctx.log("family ranking: "
                + ", ".join(f"{f.name}={s:.2f}" for f, s in ranked))
        strong = [f for f, s in ranked if s >= self.COMPOSITE_SCORE]
        sol = Solution(problem_id=pid)

        # composite first: sequential goals across families (first/then/finally)
        if len(strong) >= 2:
            order = self._composite_order(strong, ctx)
            ctx.log("[composite] chaining families: "
                    + " -> ".join(f.name for f in order))
            comp = CompositePlan(order)
            art = comp.execute(ctx)
            ok, msg = self._check(problem, art, ctx)
            sol.attempts.append({"family": "composite", "schema": "chain",
                                 "ok": ok, "msg": msg})
            self.memory.record({"problem": pid, "family": "composite",
                                "schema": "chain", "success": ok,
                                "features": self._features(ctx)})
            self.metrics.record_solve(pid, "composite", "chain",
                                      time.time() - t0, len(sol.attempts), ok)
            if ok:
                return self._finish(sol, "composite", "chain", art, ctx, t0)
            lesson = self._diagnose(art, msg, pid, "composite", "chain")
            self.memory.add_lesson(lesson)
            ctx.log(f"[composite failed] {msg}")
            ctx.log(f"[self-review] {lesson['error_type']}: {lesson['hint']}")

        # self-review loop: execute -> verify -> diagnose -> retry differently
        tried = set()
        for round_no in range(1, self.MAX_ROUNDS + 1):
            if time.time() - t0 > time_budget:
                break
            pick = self._select(ranked, ctx, tried)
            if pick is None:
                break
            fam, plan = pick
            tried.add((fam.name, plan.schema_id))
            ctx.log(f"[round {round_no}] family='{fam.name}' "
                    f"plan='{plan.name}'")
            fam.apply_rules(ctx)
            art = plan.execute(ctx)
            ok, msg = self._check(problem, art, ctx)
            sol.attempts.append({"family": fam.name, "schema": plan.schema_id,
                                 "ok": ok, "msg": msg})
            self.memory.record({"problem": pid, "family": fam.name,
                                "schema": plan.schema_id, "success": ok,
                                "features": self._features(ctx)})
            self.metrics.record_solve(pid, fam.name, plan.schema_id,
                                      time.time() - t0, len(sol.attempts), ok)
            if ok:
                return self._finish(sol, fam.name, plan.schema_id, art, ctx, t0)
            lesson = self._diagnose(art, msg, pid, fam.name, plan.schema_id)
            self.memory.add_lesson(lesson)
            ctx.log(f"[self-review] {lesson['error_type']}: {lesson['hint']}")
            sol.error = msg

        sol.trace = ctx.trace
        sol.elapsed = round(time.time() - t0, 3)
        sol.rounds = len(sol.attempts)
        return sol

    # ------------------------------------------------------------ internals
    def _select(self, ranked, ctx, tried):
        """Next (family, plan) not yet tried, honoring memory priors."""
        for fam, score in ranked:
            if score < self.FAMILY_SCORE_MIN:
                continue
            fam.apply_rules(ctx)
            for plan in fam.plans(ctx):
                if (fam.name, plan.schema_id) not in tried:
                    return fam, plan
        return None

    def _composite_order(self, strong, ctx):
        """Order composite families by their first keyword position in text
        (first/then/finally phrasing), ties by registration order."""
        t = ctx.text.lower()

        def first_pos(fam):
            hit = ctx.family_hits.get(fam.name) or {}
            positions = hit.get("positions") or {}
            if positions:
                return min(positions.values())
            return len(t)

        return sorted(strong, key=first_pos)

    def _check(self, problem, art, ctx):
        checker = problem.get("check")
        if checker is None:
            return False, "problem has no checker"
        try:
            return checker(art, ctx)
        except Exception as exc:  # noqa: BLE001
            return False, f"checker error: {exc}"

    def _diagnose(self, art, msg, pid, family, schema):
        err = ((art.error or "") + " " + (msg or "")).lower()
        if "timeout" in err:
            etype, hint = "timeout", ("المخطط تجاوز المهلة — قلّص حجم "
                                      "المسألة أو بدّل الخوارزمية")
        elif "no plan" in err or "no applicable" in err:
            etype, hint = "no_plan", ("لا مخطط منطبق — راجع استخراج الأهداف "
                                      "من النص والبيانات المهيكلة")
        elif "failed:" in err or "traceback" in err:
            etype, hint = "execution_error", ("الكود/الأمر المولّد فشل — راجع "
                                              "المدخلات وجرب المخطط البديل")
        else:
            etype, hint = "verification_mismatch", ("الناتج لا يطابق المدقق "
                                                    "المستقل — جرب مخططاً "
                                                    "آخر أو راجع فهم الهدف")
        return {"problem": pid, "family": family, "schema": schema,
                "error_type": etype, "hint": hint}

    def _features(self, ctx):
        goals = sorted(k for k in ctx.ledger if k.startswith("goal_"))
        return {"lang": ctx.task_language, "goals": goals}

    def _finish(self, sol, family, schema, art, ctx, t0) -> Solution:
        sol.success = True
        sol.family, sol.schema = family, schema
        sol.answer = art.answer
        sol.trace = ctx.trace
        sol.elapsed = round(time.time() - t0, 3)
        sol.rounds = len(sol.attempts)
        sol.evidence = ctx.ledger.provenance()   # evidence gate (anti-hallucination)
        return sol
