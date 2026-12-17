#!/usr/bin/env python3
"""التحقق من إصلاحات مراجعة v1.0.1 — عبر المسارات الحقيقية للمحرك.
يغطي: حقن الامتدادات (مرفوض معلناً)، شرط -o (امتدادات متعددة تطابق)،
حارس الأُس (مسار AST + القالب المولد)، التعارض بلا استراتيجية (يُعلن
ولا يُحل صامتاً)، وقيد مسارات run_shell."""
import os
import sys
import tempfile
import time
import shutil

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))

from agentx.core.engine import ReasoningEngine
from agentx.core.memory import MemorySystem
from agentx.core.context import TaskContext
from agentx.families import default_registry
from agentx.families import formula_parser as fp
from agentx.families.git import GitFamily
from agentx.families.terminal import TerminalFamily
from agentx.tests.problems import _top_words, term2_fixture

PASS, FAIL = [], []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("PASS" if ok else "FAIL") + f"  {name}" + (f"  ({detail})" if detail else ""))


def new_engine():
    return ReasoningEngine(registry=default_registry(), memory=MemorySystem())


MARK = "/tmp/pwn_agentx_marker"
if os.path.exists(MARK):
    os.remove(MARK)

def _freq_problem(pid, root, top_k, exts, gt):
    def check(art, ctx):
        top = (art.answer or {}).get("top") or []
        if top != gt:
            return False, f"top {top} != {gt}"
        return True, "verified"
    return {"id": pid,
            "text": "ما الكلمتان الأكثر تكرارا في المجلد المرفق؟",
            "data": {"fixture_root": root, "top_k": top_k,
                     "extensions": exts},
            "check": check}


# ---------- 1) حقن الامتدادات عبر المحرك الحقيقي ----------
root = tempfile.mkdtemp(prefix="agentx_inj_")
open(os.path.join(root, "a.py"), "w").write("alpha beta alpha")
open(os.path.join(root, "b.log"), "w").write("gamma gamma gamma")
gt = _top_words(root, ["py", "log"], 2, fold=True)
sol = new_engine().solve(
    _freq_problem("SEC-1", root, 2,
                  ["py'; touch " + MARK + "; echo '", "py", "log"], gt))
check("1a حقن الامتدادات لا ينفذ أمراً",
      not os.path.exists(MARK), "المؤشر غير موجود")
print(f"    [تشخيص 1b] success={sol.success} error={str(sol.error)[:120]}"
      f" attempts={[(a.get('family'), a.get('schema')) for a in (sol.attempts or [])]}")
check("1b المهمة نفسها تنجح برغم من الحقن",
      sol.success and (sol.answer or {}).get("top") == gt,
      f"top={((sol.answer or {}).get('top'))}")

# ---------- 2) امتدادات متعددة تطابق فعلاً (إصلاح -o) ----------
sol2 = new_engine().solve(_freq_problem("SEC-2", root, 2, ["py", "log"], gt))
check("2 امتدادان معاً يطابقان الملفات (شرط -o)",
      sol2.success and (sol2.answer or {}).get("top") == gt,
      f"top={((sol2.answer or {}).get('top'))}")
shutil.rmtree(root, ignore_errors=True)

# ---------- 3) حارس الأُس في مسار AST الداخلي ----------
t0 = time.time()
try:
    fp.evaluate(fp.parse("9**9**9"), {})
    check("3 حارس 9**9**9 يرفض قبل الحساب", False, "حُسبت بلا رفض!")
except ValueError as e:
    dt = time.time() - t0
    check("3 حارس 9**9**9 يرفض فوراً", dt < 0.5 and "refused" in str(e),
          f"{dt:.3f}s — {str(e)[:60]}")

# ---------- 4) القالب المولد (run_python) يرفض بلا تعليق ----------
from agentx.core.contracts import render
from agentx.families.formula_verification import FORMULA_VERIFY
code = render(FORMULA_VERIFY, LEFT="9**9**9", RIGHT="1",
              VARS="[]", DOMAIN="None")
ctx = TaskContext({"id": "SEC-4", "text": "تحقق", "data": {}}, [], None, None)
t0 = time.time()
rc, out, err, path = ctx.run_python(code, timeout=30)
dt = time.time() - t0
check("4 القالب المولد يرفض الأُس الضخم فوراً",
      dt < 5.0 and ("refused" in (err + out) or "FALSE" in out),
      f"rc={rc} {dt:.2f}s out={out.strip()[:40]}")

# ---------- 5) تعارض بلا استراتيجية: يُعلن ولا يُحل صامتاً ----------
ctx = TaskContext({"id": "SEC-5",
                   "text": "merge feature into main with a conflict between "
                           "the two versions",
                   "data": {}}, [], None, None)
GitFamily().apply_rules(ctx)
check("5a لا استراتيجية صامتة في الحقائق",
      "conflict_strategy" not in ctx.facts, "")
check("5b طريقة التعارض تعلن الإحباط لا الحل الصامت",
      "abort" in str(ctx.facts.get("conflict_method", "")),
      str(ctx.facts.get("conflict_method", ""))[:70])

# ---------- 6) قيد مسارات run_shell ----------
rc6, _, err6 = ctx.run_shell("ls", cwd="/")
check("6 run_shell يرفض الجذر /",
      rc6 == 126 and "refused" in err6, err6[:50])

# ---------- 7) v1.2.0 C4: allowed_roots تُفحص حتى مع cwd=None ----------
import tempfile as _tmp  # noqa: E402
root_ok = _tmp.mkdtemp(prefix="agentx_ok_")
ctx7 = TaskContext({"id": "SEC-7", "text": "تحقق",
                    "data": {"allowed_roots": [root_ok]}}, [], None, None)
outside = os.getcwd()
rc7a, _, err7a = ctx7.run_shell("pwd", cwd=None)          # خارج الجذور
os.chdir(root_ok)
rc7b, out7b, _ = ctx7.run_shell("pwd", cwd=None)          # داخل جذر مسموح
os.chdir(outside)
check("7 v1.2.0 cwd=None يخضع لـ allowed_roots (رفض خارج/قبول داخل)",
      rc7a == 126 and "refused" in err7a and rc7b == 0
      and out7b.strip() == os.path.realpath(root_ok),
      f"outside={rc7a} inside={rc7b}")
shutil.rmtree(root_ok, ignore_errors=True)

# ---------- الخلاصة ----------
print(f"\nالنتيجة: {len(PASS)} ناجح، {len(FAIL)} فاشل")
sys.exit(1 if FAIL else 0)
