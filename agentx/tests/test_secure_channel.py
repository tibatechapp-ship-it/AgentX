"""Unit tests — سلامة الرسائل HMAC (v1.1.0): التوقيع والعبث والإعادة."""
from __future__ import annotations

import json
import unittest

from agentx.core.secure_channel import (REASON_MAC, REASON_NAMESPACE,
                                        REASON_ORDER, REASON_REPLAY,
                                        REASON_SHAPE, REASON_SIZE,
                                        SecureChannel, SecureInbox,
                                        canonical_bytes, secret_from_env)

KEY = b"x" * 32


class TestSecureChannel(unittest.TestCase):
    def _pair(self, secret=KEY, sender="bridge"):
        return SecureChannel(secret, sender=sender), SecureInbox(secret)

    def test_round_trip_preserves_payload(self):
        ch, inbox = self._pair()
        msg = ch.sign({"هدف": "أقصر مسار", "queries": 3, "ok": True})
        res = inbox.receive(msg)
        self.assertTrue(res.ok, res.reason)
        self.assertEqual(res.seq, 1)
        self.assertEqual(msg["payload"]["هدف"], "أقصر مسار")

    def test_tampered_payload_rejected(self):
        ch, inbox = self._pair()
        msg = ch.sign({"n": 1})
        msg["payload"]["n"] = 999
        self.assertFalse(inbox.receive(msg).ok)
        self.assertEqual(inbox.receive(msg).reason, REASON_MAC)

    def test_tampered_mac_rejected(self):
        ch, inbox = self._pair()
        msg = ch.sign({"n": 1})
        msg["mac"] = "0" * 64
        res = inbox.receive(msg)
        self.assertEqual(res.reason, REASON_MAC)

    def test_wrong_key_rejected(self):
        ch, _ = self._pair()
        _, evil = self._pair(secret=b"y" * 32)
        msg = ch.sign({"n": 1})
        self.assertEqual(evil.receive(msg).reason, REASON_MAC)

    def test_replay_rejected(self):
        ch, inbox = self._pair()
        msg = ch.sign({"n": 1})
        self.assertTrue(inbox.receive(msg).ok)
        res = inbox.receive(msg)
        self.assertEqual(res.reason, REASON_REPLAY)

    def test_out_of_order_rejected_then_in_order_accepted(self):
        ch, inbox = self._pair()
        m1, m2, m3 = ch.sign({"n": 1}), ch.sign({"n": 2}), ch.sign({"n": 3})
        self.assertEqual(inbox.receive(m3).reason, REASON_ORDER)
        self.assertTrue(inbox.receive(m1).ok)
        self.assertTrue(inbox.receive(m2).ok)
        # الرسالة المبكرة نفسها تُقبل بعد سد الفجوة (رفض مؤقت لا نهائي)
        self.assertTrue(inbox.receive(m3).ok)
        self.assertEqual(inbox.last_seq("bridge"), 3)

    def test_namespace_mismatch_rejected(self):
        ch, inbox = self._pair()
        msg = ch.sign({"n": 1})
        msg["ns"] = "other-ns/9"
        self.assertEqual(inbox.receive(msg).reason, REASON_NAMESPACE)

    def test_missing_fields_rejected(self):
        ch, inbox = self._pair()
        msg = ch.sign({"n": 1})
        del msg["mac"]
        self.assertEqual(inbox.receive(msg).reason, REASON_SHAPE)
        msg2 = ch.sign({"n": 2})
        msg2["seq"] = True
        self.assertEqual(inbox.receive(msg2).reason, REASON_SHAPE)

    def test_canonical_order_independent_mac(self):
        a = SecureChannel(KEY, sender="a")
        b = SecureChannel(KEY, sender="a")
        m1 = a.sign({"x": 1, "y": 2})
        m2 = b.sign({"y": 2, "x": 1})
        self.assertEqual(m1["mac"], m2["mac"])
        self.assertEqual(canonical_bytes({"b": 1, "a": 2}),
                         canonical_bytes({"a": 2, "b": 1}))

    def test_secret_never_leaks(self):
        import os
        ch = SecureChannel(KEY, sender="s")
        self.assertIn("***", repr(ch))
        self.assertNotIn("xxxx", repr(ch))
        saved = os.environ.pop("AGENTX_TEST_KEY", None)
        with self.assertRaises(ValueError):
            secret_from_env("AGENTX_TEST_KEY")
        os.environ["AGENTX_TEST_KEY"] = "short"
        with self.assertRaises(ValueError):
            secret_from_env("AGENTX_TEST_KEY")
        os.environ["AGENTX_TEST_KEY"] = "k" * 40
        self.assertEqual(len(secret_from_env("AGENTX_TEST_KEY")), 40)
        if saved is not None:
            os.environ["AGENTX_TEST_KEY"] = saved
        else:
            os.environ.pop("AGENTX_TEST_KEY", None)

    def test_oversized_payload_rejected(self):
        ch, inbox = self._pair()
        with self.assertRaises(ValueError) as cm:
            ch.sign({"blob": "a" * 1_100_000})
        self.assertEqual(str(cm.exception), REASON_SIZE)

    # ---------------- v1.2.0 D1: تدوير المفتاح بلا فجوة تسلسلية ----------------
    def test_rotation_continues_seq_without_gap(self):
        ch1, inbox1 = self._pair()
        self.assertTrue(inbox1.receive(ch1.sign({"n": 1})).ok)
        self.assertTrue(inbox1.receive(ch1.sign({"n": 2})).ok)
        ch2 = ch1.rotate(b"n" * 32)                 # مفتاح جديد، تسلسل مكمل
        self.assertEqual(ch2.seq, 2)
        self.assertEqual(ch2.sender, ch1.sender)
        inbox2 = inbox1.rotate(b"n" * 32)           # المستقبِل يحمل آخر تسلسل
        self.assertEqual(inbox2.last_seq("bridge"), 2)
        res = inbox2.receive(ch2.sign({"n": 3}))
        self.assertTrue(res.ok, res.reason)         # seq=3 مباشرة بلا فجوة
        self.assertEqual(res.seq, 3)
        self.assertEqual(inbox2.last_seq("bridge"), 3)

    def test_old_key_messages_rejected_after_rotation(self):
        ch1, inbox1 = self._pair()
        stale = ch1.sign({"n": 1})                  # وقّع بالمفتاح القديم
        ch2 = ch1.rotate(b"n" * 32)
        inbox2 = inbox1.rotate(b"n" * 32)
        self.assertEqual(inbox2.receive(stale).reason, REASON_MAC)
        # وقبل التدوير كانت تُقبل على المستقبِل القديم (قاعدة التصريف)
        self.assertTrue(inbox1.receive(stale).ok)

    def test_initial_last_validated(self):
        with self.assertRaises(ValueError):
            SecureInbox(KEY, initial_last={"a": -1})
        with self.assertRaises(ValueError):
            SecureInbox(KEY, initial_last={"a": True})
        with self.assertRaises(ValueError):
            SecureInbox(KEY, initial_last={3: 1})
        inbox = SecureInbox(KEY, initial_last={"a": 5})
        self.assertEqual(inbox.last_seq("a"), 5)
        self.assertEqual(inbox.last_seq("b"), 0)

    def test_initial_seq_validated(self):
        with self.assertRaises(ValueError):
            SecureChannel(KEY, initial_seq=-1)
        with self.assertRaises(ValueError):
            SecureChannel(KEY, initial_seq=True)    # bool ليس تسلسلاً
        self.assertEqual(SecureChannel(KEY, initial_seq=7).seq, 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
