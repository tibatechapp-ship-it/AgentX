"""AgentX CLI — demo / families / rules / eval / selftest / intent / gates /
freeform / bench / freeze / regression / card / integrations / bridgeeval /
hybrideval / trace / fullcheck / health / guard."""
from __future__ import annotations

import sys
import unittest


def _engine():
    from agentx.core.engine import ReasoningEngine
    from agentx.families import default_registry
    return ReasoningEngine(registry=default_registry())


def _print_solution(sol):
    status = "PASS" if sol.success else "FAIL"
    print(f"  [{status}] family={sol.family} schema={sol.schema} "
          f"rounds={sol.rounds} time={sol.elapsed}s "
          f"evidence={len(sol.evidence)}")
    if sol.success:
        shown = str(sol.answer)
        print("  answer:", (shown[:220] + "…") if len(shown) > 220 else shown)
    else:
        print("  error:", sol.error)


def mode_demo() -> int:
    from agentx.core.context import detect_task_language
    from agentx.tests.problems import (build_p02, build_p04, build_p05,
                                       build_p10)
    eng = _engine()
    demo = [build_p02(), build_p10(), build_p04(), build_p05()]
    print("=== AgentX demo: مهمة بالعربية، مهمة بالإنجليزية، والمركّبة ===\n")
    lang_name = {"ar": "عربية", "en": "English", "mixed": "مختلطة"}
    for p in demo:
        lang = lang_name.get(detect_task_language(p["text"]), "?")
        print(f"--- {p['id']} (لغة المهمة: {lang}) ---")
        print("  task:", p["text"][:110])
        _print_solution(eng.solve(p))
        print()
    print("=== مقاييس الجلسة (السرعة والقوة) ===")
    import json
    print(json.dumps(eng.metrics.report(), ensure_ascii=False, indent=1))
    print("=== الذاكرة ===")
    print(json.dumps(eng.memory.summary(), ensure_ascii=False, indent=1))
    return 0


def mode_families() -> int:
    from agentx.families import default_registry
    reg = default_registry()
    print(f"عائلات القدرات المسجلة: {len(reg.families)} "
          "(نقطة التوسعة الوحيدة: agentx/families/__init__.py)")
    for f in reg.families:
        print(f"- {f.name:22s} {f.title} "
              f"(rules={len(f.rules)}, schemas={len(f.schemas)})")
    return 0


def mode_rules() -> int:
    from agentx.rules.base_rules import build_base_rules
    print("قواعد الأساس (تنطبق على كل مهمة):")
    for r in build_base_rules():
        print(f"- [{r.id}] {r.statement}")
    return 0


def mode_eval() -> int:
    from agentx.tests.eval_adversarial import run_eval
    run_eval()
    return 0


def mode_intent() -> int:
    """بروتوكول النية الموحد: نص حر → نية مهيكلة أو إعلان مجهول مسبّب."""
    import json
    from agentx.families import default_registry
    from agentx.intent import intent_summary, parse_intent
    samples = [
        "احسب المؤشرات الوصفية للجدول المرفق.",
        "Split the work between two machines and report the makespan.",
        "اكتب لي قصيدة قصيرة عن المطر والنوافذ.",
        "What will the stock market do tomorrow? Predict it for me.",
    ]
    registry = default_registry()
    intents = [parse_intent(t, registry=registry) for t in samples]
    for t, i in zip(samples, intents):
        d = i.as_dict()
        d["text"] = t[:70]
        print(json.dumps(d, ensure_ascii=False, indent=1))
        print()
    print("=== ملخص المجموعة ===")
    print(json.dumps(intent_summary(intents), ensure_ascii=False, indent=1))
    return 0


def mode_gates() -> int:
    """بوابتا المرحلة 0: القدرات (السجل الآلي) والحتمية (تشغيلان نظيفان
    في عمليتين مستقلتين — عتاد git/terminal محلي بالعملية)."""
    import json
    from agentx.capabilities import capability_gate, write_capabilities
    from agentx.gates import run_subprocess_determinism_report
    write_capabilities()
    ok1, details = capability_gate()
    print(json.dumps({"capability_gate": {"ok": ok1,
                                          "checks": details["checks"],
                                          "count": details["capabilities"]
                                          ["families_count"]}},
                     ensure_ascii=False, indent=1))
    drep = run_subprocess_determinism_report(
        "eval_adversarial", ["main.py", "eval"], ["report.json"])
    print(json.dumps(drep, ensure_ascii=False, indent=1))
    return 0 if (ok1 and drep["matched"]) else 1


def mode_freeform() -> int:
    """المجموعة الحرّة: 15 داخل النطاق + 5 خارج النطاق مقابل اللقطة."""
    from agentx.tests.eval_freeform import run_freeform_eval
    return 0 if run_freeform_eval()["accepted"] else 1


def mode_bench() -> int:
    """البنشفارك الموحد: كل عائلة على بيئتها بمخطط نتيجة واحد."""
    from agentx.benchmark import run_benchmark
    run_benchmark()
    return 0


def mode_freeze() -> int:
    """تجميد اللقطة المرجعية للبنشفارك (عملية صريحة يتطلبها تغيير المعيار)."""
    from agentx.regression import freeze_reference
    freeze_reference()
    return 0


def mode_regression() -> int:
    """بوابة الانحدار 1%: تخفض أي عائلة المعيار فوق العتبة = حجب الدمج."""
    from agentx.regression import regression_gate
    return 1 if regression_gate()["blocked"] else 0


def mode_card() -> int:
    """بصمة الوكيل العلنية (agent-card/1): قدرات وسطور معيارية وسلوك وحدود."""
    from agentx.agent_card import build_agent_card
    import json
    card = build_agent_card()
    print(json.dumps({"agent": card["agent"], "version": card["version"],
                      "capabilities": len(card["capabilities"]),
                      "benchmark": card["benchmark"]["overall"],
                      "determinism_sha256":
                      card["behavior"]["determinism_sha256"]},
                     ensure_ascii=False, indent=1))
    return 0


def mode_selftest() -> int:
    suite = unittest.defaultTestLoader.discover("agentx.tests",
                                                pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def mode_bridgeeval() -> int:
    from agentx.tests.bridge_eval import run_bridge_eval
    report = run_bridge_eval()
    return 0 if report["accepted"] else 1


def mode_hybrideval() -> int:
    from agentx.tests.hybrid_problems import run_hybrid_eval
    report = run_hybrid_eval()
    return 0 if report["pass_rate"] >= 95.0 else 1


def mode_trace() -> int:
    from agentx.bridge import HeuristicProvider
    from agentx.observability import TraceRecorder
    from agentx.tests.problems import all_problems
    # الجسر جزء من الأثر: عمود الترشيح يُسجل في كل سجل (agentx-trace/1)
    rec = TraceRecorder(_engine(), provider=HeuristicProvider())
    for p in all_problems():
        rec.observe(p)
    path = rec.write_jsonl("agentx/report/trace.jsonl")
    import json
    print(json.dumps(rec.summary(), ensure_ascii=False, indent=1))
    print(f"trace -> {path}")
    return 0


def mode_fullcheck() -> int:
    """Merge-gate acceptance: selftest + eval + gates + bridge + hybrid +
    freeform + regression + card + trace with measured thresholds; each
    stage runs in its OWN process (fixtures like the git repo are
    process-local, and CI runs stages in isolation)."""
    import json
    import subprocess
    from pathlib import Path

    from agentx.reporting import payload_of

    R = Path("agentx/report")

    def stage(name, *args):
        p = subprocess.run([sys.executable, "main.py", *args],
                           capture_output=True, text=True, check=False)
        return name, p.returncode, p.stdout + p.stderr

    def payload_or_empty(name):
        try:
            return payload_of(R / name)
        except Exception:  # noqa: BLE001 — غلاف مفقود/تالف = صفر
            return {}

    checks = []
    name, rc, out = stage("selftest", "selftest")
    checks.append(("selftest", rc == 0, "all unit tests OK"))

    name, rc, out = stage("eval", "eval")
    report = payload_or_empty("report.json") if rc == 0 else {}
    checks.append(("eval_pass_all", report.get("engine", {}).get(
        "pass") == report.get("engine", {}).get("total"),
        f"engine {report.get('engine', {}).get('pass')}/"
        f"{report.get('engine', {}).get('total')}"))
    checks.append(("eval_baseline_weaker", report.get("baseline", {}).get(
        "pass", 99) < report.get("baseline", {}).get("total", 98),
        f"baseline {report.get('baseline', {}).get('pass')}/"
        f"{report.get('baseline', {}).get('total')}"))

    name, rc, out = stage("gates", "gates")
    checks.append(("gates_green", rc == 0,
                   "capabilities registry + determinism (2 clean runs)"))
    drep = payload_or_empty("determinism_report.json")
    checks.append(("determinism_matched", drep.get("matched") is True,
                   f"sha {str(drep.get('sha_run1'))[:12]}…"))

    name, rc, out = stage("bridge", "bridgeeval")
    brep = payload_or_empty("bridge_report.json") if rc == 0 else {}
    checks.append(("bridge_accuracy", brep.get("correct", 0)
                   >= brep.get("accept_min", 99),
                   f"routing {brep.get('correct')}/{brep.get('total')}"))

    name, rc, out = stage("hybrid", "hybrideval")
    hrep = payload_or_empty("hybrid_report.json") if rc == 0 else {}
    checks.append(("hybrid_pass", hrep.get("pass_rate", 0) >= 95.0,
                   f"hybrid {hrep.get('pass')}/{hrep.get('total')}"))

    name, rc, out = stage("freeform", "freeform")
    frep = payload_or_empty("freeform_report.json") if rc == 0 else {}
    checks.append(("freeform_accepted", bool(frep.get("accepted")),
                   f"intent {frep.get('in_scope', {}).get('intent_matched')}"
                   f"/{frep.get('in_scope', {}).get('total')}, "
                   f"unknown "
                   f"{frep.get('out_of_scope', {}).get('unknown_declared')}"
                   f"/{frep.get('out_of_scope', {}).get('total')}, "
                   f"invention "
                   f"{frep.get('out_of_scope', {}).get('invention_count')}"))

    name, rc, out = stage("regression", "regression")
    rrep = payload_or_empty("regression_report.json") if rc == 0 else {}
    checks.append(("regression_gate", rc == 0
                   and rrep.get("blocked") is False,
                   f"benchmark vs frozen reference "
                   f"(tolerance {rrep.get('tolerance_points')}%), "
                   f"overall {rrep.get('current_overall', {}).get('pass')}/"
                   f"{rrep.get('current_overall', {}).get('total')}"))

    name, rc, out = stage("card", "card")
    checks.append(("agent_card", rc == 0
                   and Path("agentx/report/agent_card.json").exists(),
                   "agent-card/1 public fingerprint"))

    name, rc, out = stage("health", "health")
    checks.append(("health_all_ok", rc == 0
                   and Path("agentx/report/health_report.json").exists(),
                   "agentx-health/1 — صحة كل العائلات"))

    name, rc, out = stage("guard", "guard")
    checks.append(("guard_no_regression", rc == 0,
                   "قاطع الدائرة شفاف على كل المسائل الظاهرة"))

    from agentx.families import default_registry
    checks.append(("families_registered", len(default_registry().families)
                   >= 20, f"{len(default_registry().families)} families"))

    name, rc, out = stage("trace", "trace")
    checks.append(("trace_written", rc == 0
                   and Path("agentx/report/trace.jsonl").exists(),
                   "agentx/report/trace.jsonl"))

    ok = True
    print("\n=== fullcheck ===")
    for cname, passed, detail in checks:
        ok = ok and passed
        print(f"[{'PASS' if passed else 'FAIL'}] {cname}: {detail}")
    print(json.dumps({
        "engine": report.get("engine", {}),
        "baseline": report.get("baseline", {}),
        "bridge": {"correct": brep.get("correct"),
                   "total": brep.get("total")},
        "hybrid": {"pass": hrep.get("pass"), "total": hrep.get("total")},
        "freeform": {"intent": frep.get("in_scope", {}).get("intent_matched"),
                     "solver": frep.get("in_scope", {}).get("solver_pass"),
                     "unknown": frep.get("out_of_scope", {})
                     .get("unknown_declared")},
        "benchmark": {"overall": rrep.get("current_overall"),
                      "blocked": rrep.get("blocked")},
    }, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def mode_integrations() -> int:
    import json
    from agentx.families.integrations import ADAPTERS
    print("الموائمات المتاحة (فحص توفر فعلي، لا ادعاءات):")
    for ad in ADAPTERS:
        av = ad.available()
        print(f"- {ad.name:8s} binary={ad.binary or '-':8s} "
              f"available={'نعم' if av else 'لا (خطة جاهزة فقط)'}")
    sample = ADAPTERS[0].build_actions("demo-task")
    print("\nمثال خطة github:")
    print(json.dumps(sample, ensure_ascii=False, indent=1))
    return 0


def mode_health() -> int:
    """فحص صحة حتمي لكل العائلات المسجلة → تقرير JSON مرتب قابل للهاش."""
    import json
    from agentx.core.base_agent import HealthChecker, build_default_agents
    checker = HealthChecker(build_default_agents())
    rep = checker.run()
    path = checker.write()
    print(json.dumps(rep, ensure_ascii=False, indent=1, sort_keys=True))
    print(f"health -> {path}")
    return 0 if rep["overall"] == "ok" else 1


def mode_guard() -> int:
    """إثبات قاطع الدائرة: كل المسائل الظاهرة عبر GuardedRegistry تمر
    والداائر كلها closed — عزل جاهز بلا انحدار سلوكي."""
    import json
    from agentx.core.engine import ReasoningEngine
    from agentx.core.memory import MemorySystem
    from agentx.families import guarded_registry
    from agentx.tests.problems import visible_problems
    eng = ReasoningEngine(registry=guarded_registry(),
                          memory=MemorySystem())
    passed, failed = 0, []
    for p in visible_problems():
        sol = eng.solve(p)
        if sol.success:
            passed += 1
        else:
            failed.append(p["id"])
    snap = eng.registry.snapshot()
    opens = [k for k, v in snap["circuits"].items()
             if v["state"] != "closed"]
    print(json.dumps({"passed": passed,
                      "total": passed + len(failed),
                      "failed": failed, "circuits_open": opens,
                      "tick": snap["tick"]},
                     ensure_ascii=False, indent=1))
    return 0 if (not failed and not opens) else 1


MODES = {"demo": mode_demo, "families": mode_families, "rules": mode_rules,
         "eval": mode_eval, "selftest": mode_selftest, "intent": mode_intent,
         "gates": mode_gates, "freeform": mode_freeform,
         "bench": mode_bench, "freeze": mode_freeze,
         "regression": mode_regression, "card": mode_card,
         "integrations": mode_integrations,
         "bridgeeval": mode_bridgeeval, "hybrideval": mode_hybrideval,
         "trace": mode_trace, "fullcheck": mode_fullcheck,
         "health": mode_health, "guard": mode_guard}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    mode = argv[0] if argv else "demo"
    if mode in ("-h", "--help", "help"):
        print("AgentX — المحرك القواعدي متعدد اللغات ضد الهلوسة")
        print("الاستخدام: python3 main.py [demo|families|rules|eval|selftest|"
              "intent|gates|freeform|bench|freeze|regression|card|"
              "integrations|bridgeeval|hybrideval|trace|fullcheck|"
              "health|guard]")
        return 0
    fn = MODES.get(mode)
    if fn is None:
        print(f"وضع غير معروف: {mode} — الأوضاع: {', '.join(MODES)}")
        return 2
    return fn()


if __name__ == "__main__":
    raise SystemExit(main())
