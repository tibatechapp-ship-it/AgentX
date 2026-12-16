"""reporting — مخطط التقارير الإصداري الموحد (agentx-report/1).

كل تقرير (تقييم، جسر، هجين، قدرات، بوابات، حرّ) يولد من دالة واحدة
هنا: غلاف موحد يحمل رقم المخطط، نوعه، طابعه الزمني، وهاش SHA-256 للحمولة
بصيغة قانونية ثابتة (مفاتيح مرتبة) — والتحقق الآلي من سلامة الغلاف
والهاش جزء من البوابة.

الحمولة (payload) هي ما تقارن به البوابات؛ الطابع الزمني يعيش في الغلاف
فلا يكسر مقارنات الحتمية. مصدر واحد للحقيقة: لا مولد تقارير خارج هذه
الوحدة بعد الدمج.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCHEMA_ID = "agentx-report/1"
SCHEMA_VERSION = "1.0.0"
KNOWN_KINDS = {
    "eval_adversarial", "bridge_eval", "hybrid_eval", "capabilities",
    "determinism_gate", "eval_freeform",
    "benchmark", "benchmark_reference", "regression_gate", "agent_card",
}


def canonical_json(obj: Any) -> str:
    """الصيغة القانونية الثابتة: مفاتيح مرتبة، بلا فراغات، UTF-8."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def payload_sha256(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def make_report(kind: str, payload: Any,
                meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """دالة التوليد الوحيدة لكل تقارير المنصة (المهمة 1 من خطة البناء)."""
    if kind not in KNOWN_KINDS:
        raise ValueError(f"unknown report kind: {kind} "
                         f"(known: {sorted(KNOWN_KINDS)})")
    return {
        "schema": SCHEMA_ID,
        "schema_version": SCHEMA_VERSION,
        "kind": kind,
        "created_utc": datetime.now(timezone.utc).isoformat(
            timespec="seconds"),
        "payload_sha256": payload_sha256(payload),
        "meta": dict(meta or {}),
        "payload": payload,
    }


def validate_report(env: Any) -> Tuple[bool, List[str]]:
    """تحقق آلي: بنية الغلاف، النوع المعروف، وهاش الحمولة."""
    errors: List[str] = []
    if not isinstance(env, dict):
        return False, ["report is not an object"]
    if env.get("schema") != SCHEMA_ID:
        errors.append(f"schema mismatch: {env.get('schema')!r}")
    if env.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version mismatch: {env.get('schema_version')!r}")
    if env.get("kind") not in KNOWN_KINDS:
        errors.append(f"unknown kind: {env.get('kind')!r}")
    if not isinstance(env.get("payload"), dict):
        errors.append("payload is not an object")
    if not isinstance(env.get("meta"), dict):
        errors.append("meta is not an object")
    if not env.get("created_utc"):
        errors.append("missing created_utc")
    expected = env.get("payload_sha256")
    if not expected or not isinstance(expected, str) or len(expected) != 64:
        errors.append("missing/invalid payload_sha256")
    elif isinstance(env.get("payload"), dict):
        actual = payload_sha256(env["payload"])
        if actual != expected:
            errors.append("payload_sha256 does not match payload")
    return (not errors), errors


def write_report(path: Path, kind: str, payload: Any,
                 meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """الكتابة الوحيدة: غلاف موحد + إنشاء المجلد + ترميز UTF-8."""
    env = make_report(kind, payload, meta)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(env, ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return env


def read_report(path: Path) -> Dict[str, Any]:
    """قراءة متحقق منها: ترفض غلافاً تالفاً أو هاشاً لا يطابق."""
    env = json.loads(Path(path).read_text(encoding="utf-8"))
    ok, errors = validate_report(env)
    if not ok:
        raise ValueError(f"invalid report envelope {path}: {errors}")
    return env


def payload_of(path: Path) -> Dict[str, Any]:
    """اختصار للمستهلكين: الحمولة فقط بعد التحقق."""
    return read_report(path)["payload"]
