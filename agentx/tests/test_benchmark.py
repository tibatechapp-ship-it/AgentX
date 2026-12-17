"""Phase 2 tests: unified benchmark, 1% regression gate, agent card.

Benchmark-family tests run through the CLEAN subprocess runner — the
process-local fixtures (git repo, terminal folders) are mutated by any
in-process solve, so an in-process benchmark after other tests would fail
unjustly (the regression gate caught exactly this during construction).
"""
from __future__ import annotations

import unittest

from agentx.families import default_registry
from agentx.regression import (TOLERANCE_POINTS, compare, freeze_reference,
                               regression_gate, run_benchmark_clean)


class TestUnifiedBenchmark(unittest.TestCase):
    def test_every_registered_family_has_line(self):
        bench = run_benchmark_clean()
        self.assertEqual(bench["families_without_line"], [])
        registered = {f.name for f in default_registry().families}
        lines = {l["family"] for l in bench["per_family"]}
        self.assertTrue(registered <= lines,
                        f"missing lines: {sorted(registered - lines)}")

    def test_all_environments_measured(self):
        bench = run_benchmark_clean()
        measured = {e["env"] for e in bench["per_env"] if e["total"] > 0}
        self.assertEqual(measured, set(bench["environments"]))

    def test_overall_green(self):
        bench = run_benchmark_clean()
        self.assertEqual(bench["overall"]["pass"],
                         bench["overall"]["total"])


class TestRegressionGate(unittest.TestCase):
    def test_gate_green_against_frozen_reference(self):
        # v1.2.0 C7: التجميد في مسار مؤقت — selftest لا يعيد تدوير
        # المرجع الحقيقي. (كان يستدعي freeze_reference على المسار
        # الحقيقي، فتفقد بوابة الانحدار في fullcheck معناها بنيوياً:
        # مرحلة selftest تعيد التجميد قبل مرحلة regression في كل
        # تشغيل، فلا يمكن للبوابة التقاط انحدار أي التزام إطلاقاً.)
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            ref_path = Path(tmp) / "reference_benchmark.json"
            freeze_reference(path=ref_path, verbose=False)
            self.assertTrue(ref_path.exists())
            payload = regression_gate(reference_path=ref_path,
                                      verbose=False)
            self.assertFalse(payload["blocked"], payload["diffs"])
            self.assertEqual(payload["tolerance_points"], TOLERANCE_POINTS)

    def test_compare_blocks_rate_drop(self):
        ref = {"per_family": {"git": {"pass": 1, "total": 1,
                                      "pass_rate": 100.0}},
               "overall": {"pass": 41, "total": 41, "pass_rate": 100.0}}
        cur = {"per_family": [{"family": "git", "pass": 0, "total": 1,
                               "pass_rate": 0.0}],
               "overall": {"pass": 40, "total": 41, "pass_rate": 97.6},
               "families_without_line": []}
        blocked, diffs = compare(ref, cur)
        self.assertTrue(blocked)
        self.assertTrue(any(d["kind"] == "rate_drop" and
                            d["family"] == "git" for d in diffs))

    def test_compare_blocks_lost_line_and_missing_line(self):
        ref = {"per_family": {"git": {"pass": 1, "total": 1,
                                      "pass_rate": 100.0},
                              "terminal": {"pass": 2, "total": 2,
                                           "pass_rate": 100.0}},
               "overall": {"pass": 41, "total": 41, "pass_rate": 100.0}}
        cur = {"per_family": [{"family": "terminal", "pass": 2, "total": 2,
                               "pass_rate": 100.0}],
               "overall": {"pass": 40, "total": 40, "pass_rate": 100.0},
               "families_without_line": ["integrations"]}
        blocked, diffs = compare(ref, cur)
        self.assertTrue(blocked)
        kinds = {d["kind"] for d in diffs}
        self.assertIn("line_lost", kinds)          # git فقدها
        self.assertIn("no_benchmark_line", kinds)  # integrations بلا سطر

    def test_tolerance_edge_exactly_one_point_passes(self):
        """تراجع بعتبة العتبة نفسها (1.0 نقطة) يمر — فوقها يحجب."""
        ref = {"per_family": {"search": {"pass": 2, "total": 2,
                                         "pass_rate": 100.0}},
               "overall": {"pass": 41, "total": 41, "pass_rate": 100.0}}
        cur = {"per_family": [{"family": "search", "pass": 1, "total": 2,
                               "pass_rate": 50.0}],   # 50 نقطة أدنى
               "overall": {"pass": 40, "total": 41, "pass_rate": 97.6},
               "families_without_line": []}
        blocked, _ = compare(ref, cur)
        self.assertTrue(blocked)
        edge = {"per_family": [{"family": "search", "pass": 1.99,
                                "total": 2, "pass_rate": 99.0}],
                "overall": {"pass": 41, "total": 41, "pass_rate": 100.0},
                "families_without_line": []}
        blocked_edge, _ = compare(ref, edge)
        self.assertFalse(blocked_edge)


class TestAgentCard(unittest.TestCase):
    def test_card_built_from_live_sources(self):
        from agentx.agent_card import build_agent_card
        card = build_agent_card()
        self.assertEqual(card["agent"], "AgentX")
        self.assertEqual(card["card_schema"], "agent-card/1")
        self.assertGreaterEqual(len(card["capabilities"]), 20)
        self.assertGreater(card["benchmark"]["overall"]["pass_rate"], 0)
        self.assertIn("evidence_gate", card["behavior"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
