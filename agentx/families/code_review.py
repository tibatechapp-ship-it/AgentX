"""code_review — فحص ساكن حتمي لكود Python بقائمة قابلة للتنفيذ.

التحليل بـ ast + مسح المصدر: استدعاءات print، وسائط افتراضية قابلة للتحول،
except عارية، تعليقات TODO/FIXME، أسطر أطول من 100 حرف. كل ملاحظة تحمل
(الفحص/السطر/التفصيل)، والكود لا يُنفَّذ إطلاقاً — فحص ساكن فقط.
"""
from __future__ import annotations

import ast
import re

from agentx.core.contracts import Family, Plan, Rule, Schema

CHECKS = ("print_call", "mutable_default", "bare_except", "todo_comment",
          "long_line")
MAX_LINE = 100


def _scan(code: str) -> list:
    findings = []
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [{"check": "syntax_error", "line": exc.lineno or 1,
                 "detail": f"الكود لا يُحلَّل: {exc.msg}"}]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id == "print":
                findings.append({"check": "print_call", "line": node.lineno,
                                 "detail": "استدعاء print في كود الإنتاج"})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in node.args.defaults + node.args.kw_defaults:
                if d is None:
                    continue
                if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                    findings.append({
                        "check": "mutable_default", "line": d.lineno,
                        "detail": (f"وسيط افتراضي قابل للتحول في الدالة "
                                   f"'{node.name}'")})
        elif isinstance(node, ast.ExceptHandler):
            if node.type is None:
                findings.append({"check": "bare_except", "line": node.lineno,
                                 "detail": "except عارٍ يبتلع كل الأخطاء"})
    for i, line in enumerate(code.splitlines(), start=1):
        if re.search(r"#\s*(TODO|FIXME)", line, re.I):
            findings.append({"check": "todo_comment", "line": i,
                             "detail": "تعليق TODO/FIXME بلا معالج"})
        if len(line) > MAX_LINE:
            findings.append({"check": "long_line", "line": i,
                             "detail": f"سطر أطول من {MAX_LINE} حرفاً"})
    findings.sort(key=lambda f: (CHECKS.index(f["check"]), f["line"]))
    return findings


class CodeReviewFamily(Family):
    name = "code_review"
    title = "مراجعة الكود الساكنة"
    description = ("Static Python review with an executable checklist "
                   "(print calls, mutable defaults, bare except, TODO/"
                   "FIXME comments, long lines); findings carry check/"
                   "line/detail; the code is never executed.")
    keywords = ("code review", "review this code", "review the code",
                "static check", "code issues", "code problems", "lint",
                "مراجعة الكود", "راجع الكود", "فحص ساكن", "فحص الكود",
                "مشاكل الكود", "ملاحظات على الكود")

    def shape_hint(self, data) -> bool:
        return isinstance(data, dict) and isinstance(data.get("code"), str) \
            and "spec" not in data

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("CR-STATIC", "قائمة فحوصات ساكنة",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []
        cond = lambda c: self.shape_hint(c.data)  # noqa: E731

        R.append(Rule(
            "CR-0", "code_review",
            "كود للمراجعة → فحص ساكن بقائمة قابلة للتنفيذ؛ الكود المجهول "
            "لا يُنفَّذ.",
            cond,
            lambda c: c.add_fact("review_mode", "static_checklist",
                                 source=f"rule:{self.name}:CR-0")))

        R.append(Rule(
            "CR-1", "code_review",
            "كل ملاحظة تحمل (الفحص/السطر/التفصيل) بمسقطها من الكود، "
            "لا انطباعات عامة.",
            cond,
            lambda c: c.add_fact("findings_sourced", True,
                                 source=f"rule:{self.name}:CR-1")))
        return R

    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("قائمة فحوصات ساكنة", "CR-STATIC", self.name,
                    steps=[self._step])

    def _step(self, ctx, art) -> None:
        code = ctx.data["code"]
        findings = _scan(code)
        counts: dict = {}
        for f in findings:
            counts[f["check"]] = counts.get(f["check"], 0) + 1
        art.answer = {
            "findings": findings,
            "counts": counts,
            "lines": len(code.splitlines()),
            "clean": not findings,
        }
        art.ok = True
        ctx.add_fact("reviewed_lines", len(code.splitlines()),
                     source=f"family:{self.name}:data")
        ctx.add_fact("review_checks", list(CHECKS),
                     source=f"family:{self.name}:checklist")
