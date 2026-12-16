"""Gate tests: unified report schema, capabilities gate, determinism
gate, and the intent protocol (Tasks 1-4 of the build plan).
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agentx.capabilities import (build_capabilities, capability_gate,
                                 write_capabilities)
from agentx.gates import determinism_gate, strip_volatile
from agentx.intent import parse_intent
from agentx.reporting import (make_report, payload_of, read_report,
                              validate_report, write_report)
from agentx.tests.bridge_eval import run_bridge_eval


class TestReportingSchema(unittest.TestCase):
    def test_roundtrip_and_hash(self):
        env = make_report("eval_adversarial", {"a": 1, "nested": {"b": 2}})
        ok, errors = validate_report(env)
        self.assertTrue(ok, errors)
        self.assertEqual(env["payload_sha256"],
                         __import__("agentx.reporting", fromlist=["x"])
                         .payload_sha256(env["payload"]))

    def test_tampered_payload_rejected(self):
        env = make_report("bridge_eval", {"x": 1})
        env["payload"]["x"] = 999          # التلاعب بعد التوقيع
        ok, errors = validate_report(env)
        self.assertFalse(ok)
        self.assertTrue(any("sha" in e for e in errors))

    def test_unknown_kind_rejected(self):
        with self.assertRaises(ValueError):
            make_report("not_a_kind", {})

    def test_write_read_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "r.json"
            write_report(p, "capabilities", {"families_count": 20})
            env = read_report(p)
            self.assertEqual(env["payload"]["families_count"], 20)
            self.assertEqual(payload_of(p)["families_count"], 20)


class TestCapabilitiesGate(unittest.TestCase):
    def test_build_from_code(self):
        cap = build_capabilities()
        self.assertGreaterEqual(cap["families_count"], 20)
        self.assertEqual(cap["unregistered_family_modules"], [])
        names = {f["name"] for f in cap["families"]}
        self.assertIn("data_analysis", names)
        self.assertIn("schema_copy", names)
        for f in cap["families"]:
            self.assertTrue(f["source_sha256"], f["name"])

    def test_gate_passes_on_registered_code(self):
        write_capabilities()
        ok, details = capability_gate()
        self.assertTrue(ok, details["checks"])

    def test_gate_catches_unregistered_family(self):
        """ملف جديد في families/ بلا تسجيل يجب أن يفشل البوابة."""
        import importlib
        import agentx.families as pkg
        mod_path = Path(pkg.__file__).parent / "_gate_probe_family.py"
        mod_path.write_text(
            "from agentx.core.contracts import Family\n\n\n"
            "class ProbeFamily(Family):\n"
            "    name = 'probe_family'\n"
            "    title = 'بوابة: عائلة غير مسجلة'\n\n"
            "    def install(self):\n"
            "        pass\n",
            encoding="utf-8")
        try:
            importlib.invalidate_caches()
            mod = importlib.import_module(
                "agentx.families._gate_probe_family")
            cap = build_capabilities()
            self.assertIn("agentx.families._gate_probe_family:ProbeFamily",
                          cap["unregistered_family_modules"])
            ok, details = capability_gate()
            self.assertFalse(ok)          # البوابة ترفض العائلة الصامتة
        finally:
            mod_path.unlink(missing_ok=True)
            import sys
            sys.modules.pop("agentx.families._gate_probe_family", None)


class TestDeterminismGate(unittest.TestCase):
    def test_strip_volatile_removes_timing(self):
        dirty = {"rows": [{"ms": 1.5, "ok": True}],
                 "avg_ms": 9.9, "engine_ms": 3.3, "keep": "yes"}
        clean = strip_volatile(dirty)
        self.assertEqual(clean, {"rows": [{"ok": True}], "keep": "yes"})

    def test_gate_matches_on_deterministic_suite(self):
        # مجموعة الجسر حتمية بلا أزمنة: تشغيلان نظيفان متطابقان
        result = determinism_gate(lambda: run_bridge_eval(verbose=False),
                                  "bridge_eval")
        self.assertTrue(result["matched"], result)
        self.assertEqual(result["runs"], 2)
        self.assertEqual(result["sha_run1"], result["sha_run2"])

    def test_gate_detects_real_difference(self):
        counter = {"n": 0}

        def run_once():
            counter["n"] += 1
            return {"value": counter["n"]}     # غير حتمي عمداً

        result = determinism_gate(run_once, "non_deterministic_probe")
        self.assertFalse(result["matched"])
        self.assertTrue(result["diff_paths"])


class TestIntentProtocol(unittest.TestCase):
    def test_matched_in_scope(self):
        intent = parse_intent("احسب المؤشرات الوصفية للجدول المرفق.")
        self.assertEqual(intent.status, "matched")
        self.assertEqual(intent.family, "data_analysis")
        self.assertTrue(intent.alternatives)
        self.assertIn(intent.lang, ("ar", "mixed"))

    def test_unknown_declared_clean(self):
        intent = parse_intent("اكتب لي قصيدة قصيرة عن المطر والنوافذ.")
        self.assertEqual(intent.status, "unknown")
        self.assertEqual(intent.family, "")
        self.assertIn("unknown", intent.reason)

    def test_hybrid_record_carries_intent(self):
        from agentx.bridge import HeuristicProvider
        from agentx.core.engine import ReasoningEngine
        from agentx.core.memory import MemorySystem
        from agentx.families import default_registry
        from agentx.hybrid import HybridSolver
        eng = ReasoningEngine(registry=default_registry(),
                              memory=MemorySystem())
        solver = HybridSolver(eng, provider=HeuristicProvider())
        p = {"id": "IX-1", "text": "احسب المؤشرات الوصفية للجدول.",
             "data": {"columns": ["v"], "rows": [[2], [4]]},
             "check": lambda art, ctx: (True, "ok")}
        sol, record = solver.solve(p)
        self.assertTrue(sol.success)
        self.assertEqual(record["intent"]["status"], "matched")
        self.assertEqual(record["intent"]["family"], "data_analysis")
        self.assertTrue(record["intent"]["alternatives"])

    def test_alternatives_capped_at_three(self):
        intent = parse_intent("أفرز المهام على العاملين واقسم العمل بين "
                              "الماكينات أيضاً.")
        self.assertLessEqual(len(intent.alternatives), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
