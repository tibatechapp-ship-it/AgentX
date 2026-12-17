"""Unit tests — قياسات السرعة والقوة (v1.2.0 D2: تغطية مباشرة لأول مرة)."""
from __future__ import annotations

import unittest

from agentx.core.metrics import Metrics


class TestMetrics(unittest.TestCase):
    def test_record_and_report_shape(self):
        m = Metrics()
        m.record_solve("p1", "graph", "topo", 0.5, 1, True)
        m.record_solve("p2", "git", "merge", 0.25, 2, False)
        m.record_solve("p3", "graph", "topo", 0.25, 1, True)
        rep = m.report()
        self.assertEqual(rep["solves"], 3)
        self.assertEqual(rep["ok"], 2)
        self.assertEqual(rep["attempts"], 4)
        self.assertAlmostEqual(rep["total_time_s"], 1.0)
        self.assertEqual(rep["avg_ms_per_solve"], round(1000 * 1.0 / 3, 1))
        self.assertEqual(sorted(rep["by_family"]), ["git", "graph"])
        self.assertEqual(rep["by_family"]["graph"],
                         {"n": 2, "ok": 2, "time_s": 0.75})

    def test_empty_report_safe(self):
        rep = Metrics().report()
        self.assertEqual((rep["solves"], rep["ok"], rep["attempts"],
                          rep["avg_ms_per_solve"]), (0, 0, 0, 0))
        self.assertEqual(rep["by_family"], {})

    def test_family_without_name_not_in_by_family(self):
        m = Metrics()
        m.record_solve("p1", "", "schema", 0.1, 1, True)
        rep = m.report()
        self.assertEqual(rep["solves"], 1)
        self.assertEqual(rep["by_family"], {})

    def test_same_events_same_power_report(self):
        """الأبعاد القياسية (لا uptime) متطابقة لنفس تسلسل الأحداث."""
        def drive():
            m = Metrics()
            m.record_solve("p1", "graph", "topo", 0.2, 1, True)
            m.record_solve("p2", "git", "merge", 0.4, 3, False)
            return m.report()

        r1, r2 = drive(), drive()
        for k in ("solves", "ok", "attempts", "total_time_s",
                  "avg_ms_per_solve", "by_family"):
            self.assertEqual(r1[k], r2[k], k)


if __name__ == "__main__":
    unittest.main(verbosity=2)
