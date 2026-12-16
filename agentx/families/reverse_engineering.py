"""reverse_engineering — الهندسة العكسية.

تحليل ساكن عبر ast: الدوال، الوسائط، الاستدعاءات، الفروع، الحلقات،
الاستثناءات، الثوابت — مواصفة سلوكية + نقاط دخول + ملاحظات إعادة بناء،
دون تنفيذ الكود المجهول (لا تخمين: كل ما في المواصفة مستخرج من الكود).
"""
from __future__ import annotations

import ast

from agentx.core.contracts import Family, Plan, Rule, Schema


class ReverseEngineeringFamily(Family):
    name = "reverse_engineering"
    title = "الهندسة العكسية"
    description = ("استخراج مواصفة سلوكية من كود مجهول ساكناً: بنية الدوال "
                   "وتدفق الاستدعاءات وقواعد التحقق — المواصفة قبل أي تعديل، "
                   "والكود المجهول لا يُنفَّذ أبداً.")
    keywords = ("reverse", "reverse-engineer", "reverse engineer",
                "understand this code", "analyze the code",
                "analyze this code", "spec", "module", "code",
                "هندسة عكسية", "فهم الكود", "حلل الكود",
                "ماذا يفعل هذا الكود", "مواصفات الكود")

    def shape_hint(self, data) -> bool:
        return (isinstance(data, dict)
                and isinstance(data.get("code"), str)
                and len(data["code"]) > 10)

    # ------------------------------------------------------------- install
    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("RE-SPEC", "مواصفة سلوكية من الكود",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []

        def has_code(c):
            return bool(c.facts.get("goal_reverse")) \
                and self.shape_hint(c.data)

        R.append(Rule(
            "RE-0", "reverse_engineering",
            "هدف هندسة عكسية + كود مهيكل → تحليل ساكن بـ ast، لا تنفيذ.",
            has_code,
            lambda c: c.add_fact("reverse_mode", "static_ast",
                                 source=f"rule:{self.name}:RE-0")))

        R.append(Rule(
            "RE-1", "reverse_engineering",
            "المواصفة قبل التعديل: لا يُعدَّل كود مجهول قبل توثيق سلوكه.",
            has_code,
            lambda c: c.add_fact("spec_first", True,
                                 source=f"rule:{self.name}:RE-1")))

        R.append(Rule(
            "RE-2", "reverse_engineering",
            "الاختبارات تُشتق من المواصفة المستخرجة (فرع = حالة اختبار).",
            has_code,
            lambda c: c.add_fact("derive_tests_from_spec", True,
                                 source=f"rule:{self.name}:RE-2")))
        return R

    # -------------------------------------------------------------- schema
    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("مواصفة سلوكية مستخرجة بالتحليل الساكن", "RE-SPEC",
                    self.name, steps=[self._analyze])

    # ---------------------------------------------------------------- core
    def _analyze(self, ctx, art) -> None:
        code = ctx.data["code"]
        tree = ast.parse(code)      # SyntaxError propagates as step failure
        local = {n.name for n in tree.body
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        funcs = []
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            params = [a.arg for a in node.args.args]
            raises, calls = set(), set()
            branches = loops = 0
            strings = []
            for sub in ast.walk(node):
                if isinstance(sub, ast.Raise):
                    exc = sub.exc
                    if isinstance(exc, ast.Call) \
                            and isinstance(exc.func, ast.Name):
                        raises.add(exc.func.id)
                    elif isinstance(exc, ast.Name):
                        raises.add(exc.id)
                elif isinstance(sub, (ast.If, ast.IfExp)):
                    branches += 1
                elif isinstance(sub, (ast.For, ast.While)):
                    loops += 1
                elif isinstance(sub, ast.Call):
                    fn = sub.func
                    if isinstance(fn, ast.Name):
                        calls.add(fn.id)
                    elif isinstance(fn, ast.Attribute):
                        calls.add(fn.attr)
                elif isinstance(sub, ast.Constant) \
                        and isinstance(sub.value, str) \
                        and len(sub.value) <= 60:
                    strings.append(sub.value)
            funcs.append({
                "name": node.name, "params": params,
                "raises": sorted(raises), "branches": branches,
                "loops": loops, "calls": sorted(calls),
                "local_calls": sorted(calls & local),
                "literals": sorted(set(strings))[:8],
            })
        called = {c for f in funcs for c in f["local_calls"]}
        entry = [f["name"] for f in funcs if f["name"] not in called]
        module_consts = sum(1 for n in tree.body if isinstance(n, ast.Assign))
        notes = [
            f"{f['name']}: {len(f['params'])} وسائط، {f['branches']} فرع، "
            f"{f['loops']} حلقة، يرفع "
            f"{', '.join(f['raises']) or 'لا شيء'}؛ استدعاءات محلية: "
            f"{', '.join(f['local_calls']) or 'لا شيء'}"
            for f in funcs]
        spec = {
            "language": "python",
            "functions": funcs,
            "entry_points": entry,
            "module_constants": module_consts,
            "notes": notes,
            "policy": ("المواصفة مستخرجة ساكناً من الكود نفسه — لا تخمين "
                       "ولا تنفيذ للكود المجهول"),
        }
        art.answer = spec
        art.ok = True
        ctx.add_fact("reverse_spec",
                     {"functions": [f["name"] for f in funcs],
                      "entry_points": entry},
                     source=f"family:{self.name}:ast")
