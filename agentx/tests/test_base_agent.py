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
    """عائلة فاسدة البنية قصداً: بلا قواعد ولا مخططات."""
    name = "hollow"
    title = ""
    keywords = ()

    def install(self):
        self.rules = []
        self.schemas = []


class TestBaseAgent(unittest.TestCase):
    def test_all_default_families_healthy(self):
        agents = build_default_agents()
        reg = default_registry()
        self.assertEqual(len(agents), len(reg.families))
        for a in agents:
            self.assertEqual(a.health().status, "ok",
                             f"{a.name}: {a.health().as_dict()}")

    def test_degraded_when_structure_broken(self):
        rep = FamilyAgentAdapter(_HollowFamily()).health()
        self.assertEqual(rep.status, "degraded")
        self.assertFalse(rep.checks["rules_present"].ok)
        self.assertFalse(rep.checks["schemas_present"].ok)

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
