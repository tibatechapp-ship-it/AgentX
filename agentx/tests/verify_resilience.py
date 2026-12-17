#!/usr/bin/env python3
"""التحقق من وحدات المرونة v1.1.0 — عبر المسارات الحقيقية للمحرك.
يغطي: قاطع الدائرة الحتمي (عزل بعد العتبة، تهدئة عدّية، probe ناجح
وفاشل، حتمية الـsnapshot بالهاش، الشفافية الكاملة على كل المسائل
الظاهرة)، سلامة الرسائل HMAC على رسالة جسر حقيقية (عبث/إعادة/ترتيب)،
الصحة الموحدة لكل العائلات المسجلة، والاستيراد النظيف بلا site-packages.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agentx.core.base_agent import HealthChecker, build_default_agents
from agentx.core.engine import ReasoningEngine
from agentx.core.memory import MemorySystem
from agentx.core.resilience import (CircuitBreaker, GuardedRegistry,
                                    HALF_OPEN, OPEN)
from agentx.core.secure_channel import (REASON_MAC, REASON_ORDER,
                                        REASON_REPLAY, SecureChannel,
                                        SecureInbox)
from agentx.families import default_registry
from agentx.tests.problems import visible_problems
from agentx.tests.test_resilience import ScriptedFamily, _boom_problem

PASS, FAIL = [], []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("PASS" if ok else "FAIL") + f"  {name}"
          + (f"  ({detail})" if detail else ""))


def _sha(obj) -> str:
    return hashlib.sha256(json.dumps(
        obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _guarded(script, threshold=3, cooldown=2):
    from agentx.tests.test_resilience import _Wrap
    fam = ScriptedFamily()
    fam.script = script
    breaker = CircuitBreaker(failure_threshold=threshold,
                             cooldown_solves=cooldown)
    reg = GuardedRegistry(default_registry(), breaker)
    reg.families.append(_Wrap(fam, breaker))
    return (ReasoningEngine(registry=reg, memory=MemorySystem()),
            breaker)


# ---------- R1: العزل بعد العتبة (3 فشل متتالٍ عبر المحرك الحقيقي) ----------
eng, breaker = _guarded(["fail", "fail", "fail"])
for _ in range(3):
    eng.solve(_boom_problem("R1"))
ok1 = breaker.state("flaky") == OPEN and \
    breaker.snapshot()["circuits"]["flaky"]["opens"] == 1
check("R1 قاطع الدائرة يفصل بعد العتبة عبر المحرك", ok1,
      f"state={breaker.state('flaky')}")

# ---------- R2: تهدئة عدّية ثم probe ناجح يغلق ----------
eng, breaker = _guarded(["fail", "fail", "fail", "ok"])
for _ in range(3):
    eng.solve(_boom_problem("R2"))
s1 = breaker.state("flaky")
eng.solve(_boom_problem("R2"))          # تهدئة: مستبعدة → لا تسجيل
s2 = breaker.state("flaky")
eng.solve(_boom_problem("R2"))          # انتهاء التهدئة: probe ناجح
s3 = breaker.state("flaky")
b2 = CircuitBreaker(failure_threshold=3, cooldown_solves=2)
for _ in range(3):
    b2.record_failure("x")
b2.tick()
b2.tick()
s_mid = b2.state("x")                   # الحالة الوسيطة مراقبة مباشرة
check("R2 تهدئة→half_open→نجاح probe→closed",
      (s1, s2, s_mid, s3) == (OPEN, OPEN, HALF_OPEN, "closed"),
      f"محرك: {s1}→{s2}→{s3} | وسيط مباشر: {s_mid}")

# ---------- R3: فشل probe يعيد الفتح ويزيد عداد opens ----------
eng, breaker = _guarded(["fail", "fail", "fail", "fail"])
for _ in range(3):
    eng.solve(_boom_problem("R3"))
opens0 = breaker.snapshot()["circuits"]["flaky"]["opens"]
eng.solve(_boom_problem("R3"))
eng.solve(_boom_problem("R3"))
eng.solve(_boom_problem("R3"))          # probe فاشل
snap = breaker.snapshot()["circuits"]["flaky"]
check("R3 فشل probe يعيد OPEN وعداد opens يزيد",
      snap["state"] == OPEN and snap["opens"] == opens0 + 1,
      f"state={snap['state']} opens={snap['opens']}")

# ---------- R4: حتمية الـsnapshot (نفس الأحداث = نفس الهاش) ----------
def drive(b):
    b.tick()
    b.record_failure("x", "boom")
    b.record_failure("x", "boom")
    b.record_failure("x", "boom")
    b.tick()
    b.tick()
    b.record_failure("x", "probe")      # probe فاشل في half_open
b1, b2 = CircuitBreaker(), CircuitBreaker()
drive(b1)
drive(b2)
check("R4 snapshot حتمي بالهاش عبر قاطعين مستقلين",
      _sha(b1.snapshot()) == _sha(b2.snapshot()),
      _sha(b1.snapshot())[:12] + "…")

# ---------- R5: الشفافية — كل المسائل الظاهرة عبر GuardedRegistry ----------
breaker5 = CircuitBreaker()
eng5 = ReasoningEngine(registry=GuardedRegistry(default_registry(),
                                                breaker5),
                       memory=MemorySystem())
passed, failed = 0, []
for p in visible_problems():
    sol = eng5.solve(p)
    if sol.success:
        passed += 1
    else:
        failed.append(p["id"])
opens5 = [k for k, v in
          breaker5.snapshot()["circuits"].items()
          if v["state"] != "closed"]
check("R5 قاطع الدائرة شفاف: كل المسائل تمر والدوائر مغلقة",
      not failed and not opens5,
      f"{passed}/{passed + len(failed)} pass، دوائر مفتوحة: {opens5 or 'لا شيء'}")

# ---------- R6: توقيع رسالة جسر حقيقية والتحقق ----------
from agentx.bridge import HeuristicProvider
cands = HeuristicProvider().suggest(
    "احسب المؤشرات الوصفية للجدول الإحصائي المرفق.", default_registry())
payload = {"kind": "bridge_suggestions",
           "candidates": [c.as_dict() for c in cands]}
ch = SecureChannel(b"r" * 32, sender="bridge")
inbox = SecureInbox(b"r" * 32)
env = ch.sign(payload)
res6 = inbox.receive(env)
check("R6 رسالة جسر حقيقية موقعة وتُقبل",
      res6.ok and env["payload"] == payload,
      f"مرشحون={len(cands)} seq={res6.seq}")

# ---------- R7: رفض العبث (payload ثم mac) ----------
env7a = ch.sign({"k": 1})
env7a["payload"]["k"] = 42
env7b = ch.sign({"k": 2})
env7b["mac"] = "f" * 64
r7a, r7b = inbox.receive(env7a), inbox.receive(env7b)
check("R7 عبث payload أو mac يُرفض mac_mismatch",
      r7a.reason == REASON_MAC and r7b.reason == REASON_MAC)

# ---------- R8: رفض الإعادة والقفز التسلسلي ----------
ch8 = SecureChannel(b"r" * 32, sender="dev8")
inbox8 = SecureInbox(b"r" * 32)
m1 = ch8.sign({"k": 1})
first_ok = inbox8.receive(m1).ok
r8a = inbox8.receive(m1)                # إعادة نفس الرسالة
ch8._seq += 1                           # قفزة: نتخطى seq=2
m3 = ch8.sign({"k": 3})                 # seq=3 والمتوقع 2
r8b = inbox8.receive(m3)
check("R8 الإعادة والقفز التسلسلي يُرفضان",
      first_ok and r8a.reason == REASON_REPLAY
      and r8b.reason == REASON_ORDER,
      f"first={first_ok} {r8a.reason}/{r8b.reason}")

# ---------- R9: الصحة الموحدة لكل العائلات المسجلة ----------
rep = HealthChecker(build_default_agents()).run()
with tempfile.TemporaryDirectory() as tmp:
    path = str(Path(tmp) / "health_report.json")
    HealthChecker(build_default_agents()).write(path)
    written = json.loads(Path(path).read_text(encoding="utf-8"))
check("R9 صحة كل العائلات ok وتقرير agentx-health/1 مكتوب",
      rep["overall"] == "ok" and written["schema"] == "agentx-health/1"
      and written["agents_count"] == len(default_registry().families),
      f"{written['agents_count']} عائلة overall={rep['overall']}")

# ---------- R10: استيراد نظيف بلا site-packages (-S) ----------
p = subprocess.run([sys.executable, "-S", "-c",
                    "import agentx.core.resilience, "
                    "agentx.core.secure_channel, "
                    "agentx.core.base_agent; print('CLEAN')"],
                   capture_output=True, text=True)
check("R10 الوحدات الثلاث تستورد نظيفاً بلا site-packages",
      p.returncode == 0 and "CLEAN" in p.stdout,
      (p.stderr.strip().splitlines() or [""])[-1][:60])

# ---------- R11 (v1.2.0 C3): عزل الدائرة عند حدود التنفيذ داخل solve ----------
from agentx.core.resilience import _GuardedFamily  # noqa: E402
fam11 = ScriptedFamily(n_schemas=3)
fam11.script = ["fail"]
breaker11 = CircuitBreaker(failure_threshold=2, cooldown_solves=2)
reg11 = GuardedRegistry(default_registry(), breaker11)
reg11.families.append(_GuardedFamily(fam11, breaker11))
eng11 = ReasoningEngine(registry=reg11, memory=MemorySystem())
sol11 = eng11.solve(_boom_problem("R11"))
check("R11 فتح الدائرة داخل solve يحجب مخططات العائلة المعزولة فوراً",
      breaker11.state("flaky") == OPEN and fam11._calls == 2
      and not sol11.success,
      f"state={breaker11.state('flaky')} executions={fam11._calls}")

# ---------- R12 (v1.2.0 D1): تدوير مفتاح القناة بلا فجوة تسلسلية ----------
chA = SecureChannel(b"r" * 32, sender="rot")
inboxA = SecureInbox(b"r" * 32)
inboxA.receive(chA.sign({"step": 1}))
inboxA.receive(chA.sign({"step": 2}))
stale = chA.sign({"step": 3})            # آخر رسالة بالمفتاح القديم (عالقة)
drained = inboxA.receive(stale)          # قاعدة التصريف: قبولها قبل التدوير
chB = chA.rotate(b"n" * 32)              # تدوير الموقِّع: مفتاح جديد، seq مكمل
inboxB = inboxA.rotate(b"n" * 32)        # تدوير المستقبِل: يحمل آخر تسلسل
fresh = chB.sign({"step": 4})            # الرسالة الأولى بعد التدوير seq=4
r12 = inboxB.receive(fresh)
check("R12 تدوير المفتاح يكمل التسلسل ويرفض رسائل المفتاح القديم",
      drained.ok and chB.seq == 4 and r12.ok and r12.seq == 4
      and inboxB.receive(stale).reason == REASON_MAC
      and inboxB.last_seq("rot") == 4,
      f"drained={drained.ok} seq={chB.seq} fresh={r12.ok} "
      f"stale={inboxB.receive(stale).reason}")

# ---------- الخلاصة ----------
print(f"\nالنتيجة: {len(PASS)} ناجح، {len(FAIL)} فاشل")
sys.exit(1 if FAIL else 0)
