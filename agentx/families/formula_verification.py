"""Formula family — verification and simplification via rules, never memorized."""
from __future__ import annotations

import json
import re

from agentx.core.contracts import (Family, Plan, Rule, Schema, parse_answer_line,
                                 render)
from agentx.families import formula_parser as fp

FORMULA_VERIFY = '''
import math, random, itertools, json
LEFT = r"""@@LEFT@@"""
RIGHT = r"""@@RIGHT@@"""
SAFE = {"gcd": math.gcd, "lcm": math.lcm, "abs": abs, "min": min,
        "max": max, "sqrt": math.sqrt,
        "chain_sum": lambda a, n: sum(range(int(a), int(n) + 1))}
import ast as _ast
def ev(expr, env):
    # safe AST walk — no eval(): attribute access and dunder escapes are
    # impossible, powers are refused before compute (9**9**9 guard).
    src = expr.replace("^", "**")
    if "__" in src:
        raise ValueError("attribute access forbidden")
    tree = _ast.parse(src, mode="eval")
    def w(n, e):
        if isinstance(n, _ast.Expression):
            return w(n.body, e)
        if isinstance(n, _ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, _ast.Name):
            if n.id in e:
                return e[n.id]
            raise ValueError(f"free variable {n.id}")
        if isinstance(n, _ast.Call):
            if isinstance(n.func, _ast.Name) and n.func.id in e \
                    and callable(e[n.func.id]) and not n.keywords:
                return e[n.func.id](*[w(a, e) for a in n.args])
            raise ValueError("only whitelisted calls allowed")
        if isinstance(n, _ast.BinOp):
            l, r = w(n.left, e), w(n.right, e)
            op = n.op
            if isinstance(op, _ast.Add): return l + r
            if isinstance(op, _ast.Sub): return l - r
            if isinstance(op, _ast.Mult): return l * r
            if isinstance(op, _ast.Div): return l / r
            if isinstance(op, _ast.FloorDiv): return l // r
            if isinstance(op, _ast.Mod): return l % r
            if isinstance(op, _ast.Pow):
                if (isinstance(l, int) and isinstance(r, int)
                        and (abs(r) > 200 or abs(l) > 10 ** 6)):
                    raise ValueError("power refused before compute")
                return l ** r
            raise ValueError("operator not allowed")
        if isinstance(n, _ast.UnaryOp):
            v = w(n.operand, e)
            if isinstance(n.op, _ast.USub): return -v
            if isinstance(n.op, _ast.UAdd): return v
        raise ValueError("syntax not allowed")
    return w(tree, {**SAFE, **env})
VARS = @@VARS@@
DOMAIN = @@DOMAIN@@   # None | "positive" | "nonneg" — stated claim domain
def samples():
    rnd = random.Random(7)
    out = []
    if DOMAIN == "positive":
        grids = [1, 2, 3, 5, 10, 41]
        for combo in itertools.product(grids, repeat=len(VARS)):
            out.append(dict(zip(VARS, combo)))
            if len(out) > 700:
                break
        for _ in range(150):
            out.append({v: rnd.choice([rnd.randint(1, 10 ** 6),
                                       rnd.randint(1, 50)])
                        for v in VARS})
        return out
    if DOMAIN == "nonneg":
        grids = [0, 1, 2, 3, 5, 41]
    else:
        grids = [0, 1, -1, 2, 3, 5]
    for combo in itertools.product(grids, repeat=len(VARS)):
        out.append(dict(zip(VARS, combo)))
        if len(out) > 700:
            break
    for _ in range(150):
        out.append({v: rnd.choice([rnd.randint(-50, 50),
                                   rnd.uniform(-20, 20),
                                   rnd.randint(1, 10 ** 6)])
                    for v in VARS})
    return out
counter = None
tested = 0
good = 0
for env in samples():
    a_err = b_err = None
    try:
        a = ev(LEFT, env)
    except Exception as ex:
        a_err = type(ex).__name__
    try:
        b = ev(RIGHT, env)
    except Exception as ex:
        b_err = type(ex).__name__
    tested += 1
    if (a_err is None) != (b_err is None):
        counter = {"env": env, "left_error": a_err, "right_error": b_err}
        break
    if a_err is None and abs(a - b) > 1e-9 * max(1.0, abs(a), abs(b)):
        counter = {"env": env, "left": a, "right": b}
        break
    if a_err is None:
        good += 1
print("ANSWER: " + json.dumps({"verdict": "FALSE" if counter else
                               ("TRUE" if good else "UNVERIFIED"),
                               "counterexample": counter,
                               "samples": tested, "successful": good}))
'''


class FormulaFamily(Family):
    name = "formula"
    title = "التحقق من الصيغ"
    description = ("Verify claims structurally + numerically (>=120 samples "
                   "plus boundaries); simplify by canonical normalization; "
                   "verify numeric contexts directly.")
    keywords = ("formula", "verify", "identity", "simplify", "expression",
                "equation", "prove", "algebra", "algebraically", "equals",
                "equal", "valid", "sum", "integers", "mathematically",
                "true for all",
                "تحقق", "صيغة", "تساوي", "أثبت", "بسط",
                "صحيحة لكل", "تنطبق")

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [
            Schema("FV-SAMPLE", "Verify identity by parse + >=120 samples",
                   applicable=lambda c: (c.facts.get("goal_verify")
                                         and (c.data or {}).get("left")
                                         and (c.data or {}).get("right")),
                   build=self._build_verify),
            Schema("FV-SIMPLIFY", "Simplify by canonical normalization",
                   applicable=lambda c: (c.facts.get("goal_simplify")
                                         and (c.data or {}).get("expr")),
                   build=self._build_simplify),
            Schema("FV-NUMERIC", "Verify numeric context (chained count n)",
                   applicable=lambda c: (c.facts.get("chain_count") is not None
                                         and c.facts.get("numeric_formula")),
                   build=self._build_numeric),
        ]

    def shape_hint(self, data):
        if not isinstance(data, dict):
            return False
        return (("left" in data and "right" in data) or "expr" in data)

    # ------------------------------------------------------------- rules
    def _build_rules(self):
        R = []

        def fv0_eff(ctx):
            t = ctx.text.lower()
            d = ctx.data or {}
            if "simplif" in t or d.get("expr"):
                ctx.add_fact("goal_simplify", True)
            elif "verify" in t or "prove" in t or "identity" in t or d.get("left"):
                ctx.add_fact("goal_verify", True)
            if d.get("left") and d.get("right"):
                ctx.add_fact("has_pair", True)
            ctx.add_fact("variables", fp.variables(d["expr"])
                         if d.get("expr")
                         else sorted(set((d.get("variables")
                                          or (fp.variables(d["left"])
                                              + fp.variables(d["right"]))
                                          if d.get("left") else []))))

        R.append(Rule("FV-0", "formula",
                      "Goal detection: verify vs simplify; extract variables "
                      "from the expressions themselves.",
                      lambda c: self.shape_hint(c.data) or "verify" in c.text.lower()
                      or "simplif" in c.text.lower(),
                      fv0_eff))

        def fv1_eff(ctx):
            ctx.add_fact("verify_method", "canonical_or_sampling")

        R.append(Rule("FV-1", "formula",
                      "Verification = canonical equality OR numeric sampling "
                      "(>=120 samples + boundary points); a single sample "
                      "never proves an identity.",
                      lambda c: c.facts.get("goal_verify") is True
                      and c.facts.get("verify_method") is None,
                      fv1_eff))

        def fv3_eff(ctx):
            for q in ctx.extract_quoted():
                if "n" in q and any(ch in q for ch in "+-*/"):
                    ctx.add_fact("numeric_formula", q)
                    break

        R.append(Rule("FV-3", "formula",
                      "Numeric context: with a chained count n and a quoted "
                      "formula, verify by direct computation (lemma M2 gives "
                      "the right side).",
                      lambda c: c.facts.get("chain_count") is not None
                      and c.facts.get("numeric_formula") is None,
                      fv3_eff))
        return R

    # ------------------------------------------------------------ schemas
    @staticmethod
    def _chainify(expr):
        """1+2+...+n -> chain_sum(1, n): arithmetic series in eval-time env."""
        m = re.match(r"^\s*(\d+)\s*\+\s*.*?\.\.\.\s*\+\s*([A-Za-z_]\w*)\s*$",
                     str(expr))
        if m:
            return f"chain_sum({m.group(1)}, {m.group(2)})"
        return expr

    @staticmethod
    def _vars_of(expr):
        try:
            return fp.variables(expr)
        except Exception:
            # function-call form (chain_sum(1, n)) — identifier scan instead
            return [t for t in re.findall(r"\b[A-Za-z_]\w*\b", str(expr))
                    if t != "chain_sum"]

    def _build_verify(self, ctx):
        def step(ctx, art):
            d = ctx.data
            # soundness: sample EVERY variable of both sides, even when the
            # problem's "variables" list is incomplete (a variable that is
            # never sampled makes both sides error identically -> fake TRUE)
            left, right = self._chainify(d["left"]), self._chainify(d["right"])
            varnames = sorted(set(
                (d.get("variables") or []) + self._vars_of(left)
                + self._vars_of(right)))
            if '"""' in d["left"] or '"""' in d["right"]:
                raise ValueError("expression contains triple quotes")
            # claim domain: explicit in data, else stated in the task text
            # ("لكل عدد صحيح موجب" / "for all positive integers")
            domain = d.get("domain")
            if domain not in ("positive", "nonneg"):
                domain = ("positive" if re.search(
                    r"موجب|طبيعي|positive integers?|natural numbers?",
                    ctx.text, re.I) else None)
            code = render(FORMULA_VERIFY,
                          LEFT=left, RIGHT=right,
                          VARS=json.dumps(varnames),
                          DOMAIN=json.dumps(domain))
            rc, out, err, path = ctx.run_python(code, timeout=30)
            art.code = code
            art.detail["code_path"] = path
            art.output = out
            if rc == 0:
                ans = parse_answer_line(out)
                if ans is not None:
                    art.answer = ans
                    art.ok = True
                    return
            art.error = (err or out or "no ANSWER line")[-400:]
        return Plan("identity_sampling", "FV-SAMPLE", self.name, [step])

    def _build_simplify(self, ctx):
        def step(ctx, art):
            expr = ctx.data["expr"]
            simplified = fp.normalize(fp.parse(expr))
            # self-verification (rule P3): numeric equivalence check
            varnames = sorted(set(fp.variables(expr) + fp.variables(simplified)))
            import random
            rnd = random.Random(11)
            ok = True
            for _ in range(80):
                env = {v: rnd.choice([rnd.randint(-30, 30),
                                      rnd.uniform(-10, 10)]) for v in varnames}
                try:
                    a = fp.evaluate(fp.parse(expr), env)
                    b = fp.evaluate(fp.parse(simplified), env)
                except Exception:
                    continue
                if abs(a - b) > 1e-9 * max(1.0, abs(a), abs(b)):
                    ok = False
                    break
            art.code = f"# normalize({expr!r}) -> {simplified!r}"
            if ok:
                art.answer = {"simplified": simplified, "self_checked": 80}
                art.ok = True
            else:
                art.error = "normalization failed self-verification"
        return Plan("canonical_simplify", "FV-SIMPLIFY", self.name, [step])

    def _build_numeric(self, ctx):
        def step(ctx, art):
            n = int(ctx.facts["chain_count"])
            formula = ctx.facts["numeric_formula"]
            left = fp.evaluate(fp.parse(formula), {"n": n})
            right = sum(range(1, n + 1))  # lemma M2: sum(1..n)
            ok = abs(left - right) < 1e-9 * max(1.0, abs(left), abs(right))
            art.code = f"eval({formula!r}, n={n}) == sum(range(1, n+1))"
            art.answer = {"verdict": "TRUE" if ok else "FALSE", "n": n,
                          "left": left, "right": right}
            art.ok = True
        return Plan("numeric_context_verify", "FV-NUMERIC", self.name, [step])
