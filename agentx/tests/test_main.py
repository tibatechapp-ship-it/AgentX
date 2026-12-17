"""Unit tests — سطح CLI (v1.2.0 D2): أوضاع كاملة، help، ورفض معلن."""
from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout

from agentx import main as cli


class TestCLI(unittest.TestCase):
    def test_all_modes_callable_and_unique(self):
        """19 وضعاً مسجلاً كلها دوال قابلة للاستدعاء بلا تكرار أسماء."""
        self.assertEqual(len(cli.MODES), 19)
        self.assertEqual(len(set(cli.MODES)), 19)
        for name, fn in cli.MODES.items():
            self.assertTrue(callable(fn), name)

    def test_help_lists_every_mode(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--help"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        for mode in cli.MODES:
            self.assertIn(mode, out, f"help لا يذكر {mode}")

    def test_unknown_mode_refused_with_rc2(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["does-not-exist"])
        self.assertEqual(rc, 2)
        self.assertIn("does-not-exist", buf.getvalue())

    def test_light_modes_exit_zero(self):
        """الأوضاع الخفيفة (لا عمليات فرعية) تعمل فعلاً على السجل الحقيقي."""
        for mode in ("families", "rules"):
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main([mode])
            self.assertEqual(rc, 0, mode)
            self.assertTrue(buf.getvalue().strip(), mode)

    def test_docstring_lists_all_modes(self):
        """v1.2.0 C6: سطر الوثيقة يتطابق مع الأوضاع المسجلة."""
        doc = (cli.__doc__ or "")
        for mode in cli.MODES:
            self.assertIn(mode, doc, f"docstring يغفل {mode}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
