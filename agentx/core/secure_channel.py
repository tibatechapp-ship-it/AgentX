"""secure_channel — سلامة الرسائل بين مكونات المنظومة (HMAC-SHA256).

العقد: الرسالة مغلّف متعاقب {"ns","sender","seq","payload","mac"}:
- التوقيع hmac-sha256 على البايتات التعاقدية (مفاتيح مرتبة، فواصل
  ثابتة، UTF-8) — نفس الرسالة تنتج نفس الـmac دائماً عبر أي طرف.
- مقارنة زمن ثابت (hmac.compare_digest) لمنع هجمات التوقيت.
- حماية الإعادة والترتيب: seq يجب أن يكون آخر تسلسل مُستلم من المرسل
  نفسه +1 بالضبط (المُستقبل الأول يجب أن يبدأ بـ seq=1).
- السلامة فقط لا السرية: لا تشفير هنا؛ النقل السري طبقة نقل مستقلة.
- المفتاح لا يُطبع ولا يُسجل أبداً (repr محمي والرسائل لا تذكره).

صفر اعتماديات: hmac/hashlib/json/os من المكتبة القياسية فقط.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

SCHEMA = "agentx-secure-msg/1"
NAMESPACE_DEFAULT = "agentx-secure-msg/1"
MIN_SECRET_BYTES = 32
MAX_PAYLOAD_BYTES = 1_000_000

OK = "ok"
REASON_SHAPE = "shape"
REASON_NAMESPACE = "namespace"
REASON_MAC = "mac_mismatch"
REASON_REPLAY = "replay"
REASON_ORDER = "seq_order"
REASON_SIZE = "payload_too_large"


def canonical_bytes(obj: Any) -> bytes:
    """التمثيل التعاقدي: مفاتيح مرتبة، فواصل ثابتة، UTF-8 — يهاش ويوقَّع."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


def derive_key(secret: bytes, domain: str) -> bytes:
    """اشتقاق مفتاح لكل استخدام (فصل النطاقات) — hmac بسيط حتمي."""
    return hmac.new(secret, domain.encode("utf-8"),
                    hashlib.sha256).digest()


def secret_from_env(var: str = "AGENTX_CHANNEL_KEY") -> bytes:
    """المفتاح من البيئة — خطأ نظيف بلا أي صدى لقيمة المفتاح."""
    raw = os.environ.get(var)
    if not raw:
        raise ValueError(f"متغير البيئة {var} مفقود — لا قناة دون مفتاح")
    if len(raw.encode("utf-8")) < MIN_SECRET_BYTES:
        raise ValueError(f"مفتاح {var} أقصر من {MIN_SECRET_BYTES} بايت")
    return raw.encode("utf-8")


@dataclass
class VerifyResult:
    ok: bool
    reason: str
    seq: int = 0


class SecureChannel:
    """طرف مُوقِّع: يرقّم رسائله تسلسلياً ويوقعها — repr لا يكشف المفتاح.

    تدوير المفتاح (v1.2.0 D1): `rotate(new_secret)` يعيد طرفاً جديداً
    بنفس المرسل/النطاق ويكمل التسلسل من حيث انتهى القديم — فلا فجوة
    ترتيب عند المستقبِل، ورسائل المفتاح القديم تُرفض mac_mismatch تلقائياً
    لأن الـmac مرتبط بالمفتاح. مخطط الغلاف لا يتغير.
    """

    def __init__(self, secret: bytes, sender: str = "default",
                 namespace: str = NAMESPACE_DEFAULT,
                 initial_seq: int = 0) -> None:
        if not isinstance(secret, bytes) or \
                len(secret) < MIN_SECRET_BYTES:
            raise ValueError("سر القناة غير صالح (bytes >= 32 بايت)")
        if not isinstance(initial_seq, int) or isinstance(initial_seq, bool) \
                or initial_seq < 0:
            raise ValueError("initial_seq يجب أن يكون عدداً صحيحاً >= 0")
        self._key = derive_key(secret, namespace)
        self.sender = sender
        self.namespace = namespace
        self._seq = initial_seq

    def __repr__(self) -> str:  # المفتاح لا يظهر أبداً
        return (f"SecureChannel(sender={self.sender!r}, "
                f"seq={self._seq}, key=***)")

    def _mac(self, ns: str, sender: str, seq: int, payload: Any) -> str:
        body = canonical_bytes({"ns": ns, "sender": sender,
                                "seq": seq, "payload": payload})
        return hmac.new(self._key, body, hashlib.sha256).hexdigest()

    def sign(self, payload: Any) -> Dict[str, Any]:
        """يوقّع ويرقّم — payload JSON-able فقط، والحد الأقصى مفروض."""
        raw = canonical_bytes(payload)
        if len(raw) > MAX_PAYLOAD_BYTES:
            raise ValueError(REASON_SIZE)
        self._seq += 1
        return {"ns": self.namespace, "sender": self.sender,
                "seq": self._seq, "payload": payload,
                "mac": self._mac(self.namespace, self.sender,
                                 self._seq, payload)}

    @property
    def seq(self) -> int:
        return self._seq

    def rotate(self, new_secret: bytes) -> "SecureChannel":
        """تدوير المفتاح: طرف جديد بمفتاح مُشتق من سر جديد، نفس المرسل
        والنطاق، والتسلسل يكمل بلا فجوة — انقطاع المفتاح لا يقطع القناة."""
        return SecureChannel(new_secret, sender=self.sender,
                             namespace=self.namespace,
                             initial_seq=self._seq)


class SecureInbox:
    """مُستقبِل يتحقق من التغليف + الإعادة + الترتيب لكل مرسل على حدة.

    تدوير المفتاح (v1.2.0 D1): `rotate(new_secret)` يعيد مُستقبِلاً جديداً
    حامل آخر تسلسل مستلم من كل مرسل — فلا فجوة ترتيب بعد التدوير.
    قاعدة التشغيل: جفِّف رسائل المفتاح القديم العالقة إلى المُستقبِل
    القديم أولاً، ثم دوِّر المُستقبِل والمُوقِّع معاً.
    """

    def __init__(self, secret: bytes,
                 namespace: str = NAMESPACE_DEFAULT,
                 initial_last: Optional[Dict[str, int]] = None) -> None:
        self._key = derive_key(secret, namespace)
        self.namespace = namespace
        self._last: Dict[str, int] = {}
        if initial_last:
            for s, v in initial_last.items():
                if not isinstance(s, str) or not isinstance(v, int) \
                        or isinstance(v, bool) or v < 0:
                    raise ValueError("initial_last يجب أن يكون قاموس "
                                     "مرسل->تسلسل صحيح >= 0")
                self._last[s] = v

    def __repr__(self) -> str:
        return (f"SecureInbox(senders={sorted(self._last)}, key=***)")

    def receive(self, envelope: Dict[str, Any]) -> VerifyResult:
        """فحوص بالترتيب: الشكل ← النطاق ← الطول ← الmac ← التسلسل."""
        if not isinstance(envelope, dict) or \
                not {"ns", "sender", "seq", "payload", "mac"} \
                <= set(envelope):
            return VerifyResult(False, REASON_SHAPE)
        ns = envelope["ns"]
        sender = envelope["sender"]
        seq = envelope["seq"]
        if ns != self.namespace or not isinstance(sender, str):
            return VerifyResult(False, REASON_NAMESPACE)
        if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
            return VerifyResult(False, REASON_SHAPE)
        payload = envelope["payload"]
        try:
            if len(canonical_bytes(payload)) > MAX_PAYLOAD_BYTES:
                return VerifyResult(False, REASON_SIZE)
        except (TypeError, ValueError):
            return VerifyResult(False, REASON_SHAPE)
        body = canonical_bytes({"ns": ns, "sender": sender,
                                "seq": seq, "payload": payload})
        expected = hmac.new(self._key, body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, str(envelope["mac"])):
            return VerifyResult(False, REASON_MAC)
        last = self._last.get(sender, 0)
        if seq != last + 1:
            reason = REASON_REPLAY if seq <= last else REASON_ORDER
            return VerifyResult(False, reason, seq)
        self._last[sender] = seq
        return VerifyResult(True, OK, seq)

    def last_seq(self, sender: str) -> int:
        return self._last.get(sender, 0)

    def rotate(self, new_secret: bytes) -> "SecureInbox":
        """تدوير مفتاح المُستقبِل مع حمل آخر تسلسل لكل مرسل — الجانبان
        (موقِّع ومُستقبِل) يُدوَّران معاً بعد تصريف العالق."""
        return SecureInbox(new_secret, namespace=self.namespace,
                           initial_last=dict(self._last))
