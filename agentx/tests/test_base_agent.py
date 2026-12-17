"""Unit tests — BaseAgent والصحة الحتمية (v1.1.0)."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from agentx.core.base_agent import (FamilyAgentAdapter, HealthChecker,
                                    build_default_agents)
from agentx.core.contracts import Family
from agentx.families import default_registry


class _HollowFamily(Family):
    """عائلة فاسدة البنية قصداً: بلا قواعد ولا مخططات ولا كلمات."""
    name = "hollow"
    title = ""
    keywords = ()

    def install(self):
        self.rules = []
        self.schemas = []


class _PartialFamily(Family):
    """عائلة ناقصة قصداً: مخططات موجودة والبقية مفقودة → degraded."""
    name = "partial"
    title = ""
    keywords = ("zzz-partial-marker",)

    def install(self):
        self.rules = []
        self.schemas = [object()]


class TestBaseAgent(unittest.TestCase):
    def test_all_default_families_healthy(self):
        agents = build_default_agents()
        reg = default_registry()
        self.assertEqual(len(agents), len(reg.families))
        for a in agents:
            self.assertEqual(a.health().status, "ok",
                             f"{a.name}: {a.health().as_dict()}")

    def test_down_when_structure_fully_broken(self):
        """v1.2.0 C2: فشل كل الفحوص = down (الحالة كانت ميتة سابقاً)."""
        rep = FamilyAgentAdapter(_HollowFamily()).health()
        self.assertEqual(rep.status, "down")
        self.assertFalse(rep.checks["rules_present"].ok)
        self.assertFalse(rep.checks["schemas_present"].ok)

    def test_degraded_when_structure_partially_broken(self):
        rep = FamilyAgentAdapter(_PartialFamily()).health()
        self.assertEqual(rep.status, "degraded")
        self.assertTrue(rep.checks["schemas_present"].ok)
        self.assertFalse(rep.checks["rules_present"].ok)

    def test_overall_aggregates_worst_status(self):
        """v1.2.0 C2: down يسحب الإجمالي إلى down، وdegraded إلى degraded."""
        from agentx.families.graph import GraphFamily
        checker = HealthChecker([
            FamilyAgentAdapter(_PartialFamily()),
            FamilyAgentAdapter(GraphFamily()),
        ])
        self.assertEqual(checker.run()["overall"], "degraded")
        checker2 = HealthChecker([
            FamilyAgentAdapter(_HollowFamily()),
            FamilyAgentAdapter(_PartialFamily()),
            FamilyAgentAdapter(GraphFamily()),
        ])
        self.assertEqual(checker2.run()["overall"], "down")

    def test_version_single_source(self):
        """v1.2.0 C1: نسخة الحزمة من مصدر واحد — __init__ ↔ pyproject ↔
        تقرير الصحة؛ ونسخة المحرك الثابتة عقد منفصل لا يتبع الحزمة."""
        import re
        from pathlib import Path
        import agentx
        from agentx.core import base_agent
        root = Path(__file__).resolve().parents[2]
        py = (root / "pyproject.toml").read_text(encoding="utf-8")
        m = re.search(r'^version\s*=\s*"([^"]+)"', py, re.M)
        self.assertEqual(agentx.__version__, m.group(1))
        self.assertEqual(base_agent.VERSION, agentx.__version__)
        from agentx.core.engine import ReasoningEngine
        self.assertEqual(ReasoningEngine.VERSION, "1.0.0")  # عقد مقفل

    def test_capabilities_and_describe(self):
        from agentx.families.graph import GraphFamily
        a = FamilyAgentAdapter(GraphFamily())
        self.assertTrue(a.capabilities())
        d = a.describe()
        self.assertEqual(d["name"], "graph")
        self.assertEqual(d["status"], "ok")
        self.assertIn("capabilities", d)

    def test_health_report_deterministic(self):
        r1 = HealthChecker(build_default_agents()).run()
        r2 = HealthChecker(build_default_agents()).run()
        sha = lambda x: hashlib.sha256(json.dumps(
            x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        self.assertEqual(sha(r1), sha(r2))
        self.assertEqual(r1["schema"], "agentx-health/1")
        self.assertEqual(r1["overall"], "ok")

    def test_write_report_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "nested" / "health_report.json")
            HealthChecker(build_default_agents()).write(path)
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], "agentx-health/1")
            self.assertEqual(data["agents_count"],
                             len(default_registry().families))


if __name__ == "__main__":
    unittest.main(verbosity=2)
