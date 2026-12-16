"""Formula algebra utilities: tokenizer, shunting-yard parser, AST eval,
canonical normalization (fold / identities / like-term collection), sampling.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List

_FUNCS = {
    "gcd": math.gcd, "lcm": math.lcm, "abs": abs,
    "min": min, "max": max, "sqrt": math.sqrt,
}
_PREC = {"+": 1, "-": 1, "*": 2, "/": 2, "%": 2, "**": 4}
_RIGHT = {"**"}

_TOKEN_RE = re.compile(r"\s*(?:(\d+\.\d+|\.\d+|\d+)|([A-Za-z_][A-Za-z_0-9]*)"
                       r"|(\*\*|\^|[-+*/%(),]))")


def tokenize(src: str) -> List[tuple]:
    out, pos = [], 0
    while pos < len(src):
        m = _TOKEN_RE.match(src, pos)
        if not m or m.end() == pos:
            if src[pos:].strip() == "":
                break
            raise ValueError(f"bad token at {pos}: {src[pos:pos+8]!r}")
        num, name, op = m.groups()
        if num is not None:
            out.append(("num", float(num) if "." in num else int(num)))
        elif name is not None:
            out.append(("name", name))
        else:
            out.append(("op", "**" if op == "^" else op))
        pos = m.end()
    return out


def parse(src: str):
    """Shunting-yard -> AST tuples: ('n',v) ('v',name) ('b',op,l,r) ('c',fn,args)."""
    toks = tokenize(src)
    out, stack = [], []
    prev = None  # previous meaningful token type for unary detection
    i = 0
    while i < len(toks):
        kind, val = toks[i]
        if kind == "num":
            out.append(("n", val)); prev = "val"
        elif kind == "name":
            if i + 1 < len(toks) and toks[i + 1] == ("op", "("):
                stack.append(("fn", val)); prev = "fn"
            else:
                out.append(("v", val)); prev = "val"
        elif val == "(":
            stack.append(("par", "(")); prev = "par"
        elif val == ")":
            while stack and stack[-1][0] != "par":
                _apply(out, stack.pop())
            if not stack:
                raise ValueError("unbalanced )")
            stack.pop()  # drop (
            if stack and stack[-1][0] == "fn":
                _apply_fn(out, stack.pop())
            prev = "val"
        elif val == ",":
            while stack and stack[-1][0] != "par":
                _apply(out, stack.pop())
            prev = "comma"
        elif val == "-" and (prev is None or prev in {"op", "fn", "par", "comma"}):
            # unary minus: rewrite as (0 - x)
            out.append(("n", 0))
            stack.append(("op", "-"))
            prev = "op"
        elif val == "+" and (prev is None or prev in {"op", "fn", "par", "comma"}):
            prev = "op"  # unary plus: ignore
        elif val in _PREC or val == "**":
            while stack and stack[-1][0] == "op":
                top = stack[-1][1]
                p_top, p_cur = _PREC[top], _PREC[val]
                if (p_top > p_cur or (p_top == p_cur and val not in _RIGHT)):
                    _apply(out, stack.pop())
                    continue
                break
            stack.append(("op", val)); prev = "op"
        else:
            raise ValueError(f"unexpected token {val!r}")
        i += 1
    while stack:
        item = stack.pop()
        if item[0] == "par":
            raise ValueError("unbalanced (")
        if item[0] == "fn":
            _apply_fn(out, item)
        else:
            _apply(out, item)
    if len(out) != 1:
        raise ValueError(f"malformed expression: {src!r}")
    return out[0]


def _apply(out, item):
    if item[0] != "op" or len(out) < 2:
        raise ValueError("malformed expression")
    r = out.pop(); l = out.pop()
    out.append(("b", item[1], l, r))


def _apply_fn(out, item):
    if not out:
        raise ValueError("malformed call")
    arg = out.pop()
    out.append(("c", item[1], [arg]))


def evaluate(node, env: Dict[str, Any]):
    kind = node[0]
    if kind == "n":
        return node[1]
    if kind == "v":
        if node[1] not in env:
            raise NameError(f"free variable {node[1]}")
        return env[node[1]]
    if kind == "b":
        _, op, l, r = node
        a, b = evaluate(l, env), evaluate(r, env)
        if op == "+": return a + b
        if op == "-": return a - b
        if op == "*": return a * b
        if op == "/": return a / b
        if op == "%": return a % b
        if op == "**":
            # power guard BEFORE computing: 9**9**9 eats minutes and
            # gigabytes (a single bigint pow cannot be interrupted mid-C).
            if (isinstance(a, int) and isinstance(b, int)
                    and (abs(b) > 200 or abs(a) > 10 ** 6)):
                raise ValueError(
                    f"power refused before compute: {a}**{b} "
                    "(base must be <= 1e6 and exponent <= 200)")
            return a ** b
    if kind == "c":
        _, fn, args = node
        return _FUNCS[fn](*[evaluate(a, env) for a in args])
    raise ValueError(f"bad node {node!r}")


# ------------------------------------------------------------- normalization

def _is_const(x):
    return x[0] == "n"


def _flat_add(node, sign=1, acc=None):
    """Collect signed additive terms as (sign, node) pairs."""
    acc = [] if acc is None else acc
    if node[0] == "b" and node[1] in ("+", "-"):
        _flat_add(node[2], sign, acc)
        _flat_add(node[3], sign if node[1] == "+" else -sign, acc)
    else:
        acc.append((sign, node))
    return acc


def _split_coef(node):
    """Return (coef, node_without_numeric_factor) for multiplicative terms."""
    if node[0] == "n":
        return node[1], ("n", 1)
    if node[0] == "b" and node[1] == "*":
        lc, ln = _split_coef(node[2])
        rc, rn = _split_coef(node[3])
        return lc * rc, _mul_clean(ln, rn)
    if node[0] == "b" and node[1] == "/":
        lc, ln = _split_coef(node[2])
        if node[3][0] == "n" and node[3][1] != 0:
            return lc / node[3][1], ln
    return 1, node


def _mul_clean(a, b):
    if a == ("n", 1):
        return b
    if b == ("n", 1):
        return a
    return ("b", "*", a, b)


def _norm_mul(node):
    if node[0] != "b" or node[1] != "*":
        return _norm(node)
    l, r = _norm(node[2]), _norm(node[3])
    if _is_const(l) and _is_const(r):
        return ("n", l[1] * r[1])
    if l == ("n", 0) or r == ("n", 0):
        return ("n", 0)
    if l == ("n", 1):
        return r
    if r == ("n", 1):
        return l
    factors = []
    for side in (l, r):
        if side[0] == "b" and side[1] == "*":
            factors += [side[2], side[3]]
        else:
            factors.append(side)
    consts = [f for f in factors if _is_const(f)]
    syms = sorted((to_string(f) for f in factors if not _is_const(f)))
    # rebuild as nested binary ops over sorted symbolic factors
    if consts:
        c = ("n", math.prod(f[1] for f in consts))
        syms = [to_string(c)] + syms
    node_out = None
    for s in syms:
        node_out = parse(s) if node_out is None else ("b", "*", node_out, parse(s))
    return node_out


def _norm(node):
    kind = node[0]
    if kind in ("n", "v"):
        return node
    if kind == "c":
        return ("c", node[1], [_norm(a) for a in node[2]])
    _, op, l, r = node
    l, r = _norm(l), _norm(r)
    if _is_const(l) and _is_const(r):
        try:
            if op == "+": return ("n", l[1] + r[1])
            if op == "-": return ("n", l[1] - r[1])
            if op == "*": return ("n", l[1] * r[1])
            if op == "/" and r[1] != 0: return ("n", l[1] / r[1])
            if op == "%" and r[1] != 0: return ("n", l[1] % r[1])
            if op == "**": return ("n", l[1] ** r[1])
        except (ZeroDivisionError, OverflowError, ValueError):
            pass
    if op == "+" and r == ("n", 0): return l
    if op == "+" and l == ("n", 0): return r
    if op == "-" and r == ("n", 0): return l
    if op == "*" and (l == ("n", 0) or r == ("n", 0)): return ("n", 0)
    if op == "*" and l == ("n", 1): return r
    if op == "*" and r == ("n", 1): return l
    if op == "/" and r == ("n", 1): return l
    if op == "**" and r == ("n", 1): return l
    if op == "**" and r == ("n", 0): return ("n", 1)
    if op == "*":
        return _norm_mul(("b", "*", l, r))
    return ("b", op, l, r)


def normalize(node):
    """Canonical form: fold constants, drop identities, collect like terms."""
    node = _norm(node)
    if node[0] == "b" and node[1] in ("+", "-"):
        terms = []
        for sign, t in _flat_add(node):
            t = _norm_mul(t)
            coef, rest = _split_coef(t)
            terms.append((sign * coef, rest))
        merged: Dict[str, list] = {}
        const_coef = 0
        for coef, rest in terms:
            if rest[0] == "n":  # pure constant term -> single numeric bucket
                const_coef += coef
                continue
            key = to_string(rest)
            merged.setdefault(key, {"coef": 0, "node": rest})
            merged[key]["coef"] += coef
        parts = []
        if const_coef:
            if isinstance(const_coef, float) and const_coef.is_integer():
                const_coef = int(const_coef)
            parts.append(("+" if const_coef > 0 else "-",
                          to_string(("n", abs(const_coef)))))
        for key in sorted(merged):
            coef = merged[key]["coef"]
            rest = merged[key]["node"]
            if coef == 0:
                continue
            if coef == 1:
                parts.append(("+", key))
            elif coef == -1:
                parts.append(("-", key))
            else:
                if isinstance(coef, float) and coef.is_integer():
                    coef = int(coef)
                parts.append(("+" if coef > 0 else "-", f"{abs(coef)}*{key}"))
        if not parts:
            return "0"
        out = ""
        for sign, s in parts:
            if not out:
                out = s if sign == "+" else "-" + s
            else:
                out += f" {sign} {s}"
        return out
    return to_string(node)


def to_string(node, parent_prec: int = 0) -> str:
    kind = node[0]
    if kind == "n":
        v = node[1]
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return repr(v) if isinstance(v, float) else str(v)
    if kind == "v":
        return node[1]
    if kind == "c":
        return f"{node[1]}({','.join(to_string(a) for a in node[2])})"
    _, op, l, r = node
    p = _PREC[op]
    ls = to_string(l, p)
    rs = to_string(r, p + (0 if op in _RIGHT else 1))
    s = f"{ls}{op}{rs}"
    return f"({s})" if p < parent_prec else s


def variables(src_or_node) -> List[str]:
    node = parse(src_or_node) if isinstance(src_or_node, str) else src_or_node
    found = set()

    def walk(n):
        if n[0] == "v":
            found.add(n[1])
        elif n[0] == "b":
            walk(n[2]); walk(n[3])
        elif n[0] == "c":
            for a in n[2]:
                walk(a)
    walk(node)
    return sorted(found)


def counterexample(left: str, right: str, varnames: List[str],
                   samples: int = 150):
    """Search numeric counterexamples; returns (is_equal, counter, tested)."""
    import itertools
    import random

    grids = [0, 1, -1, 2, 3, 5, -13, 1000, 0.5]
    envs = []
    if varnames:
        for combo in itertools.product(grids[:6], repeat=min(len(varnames), 3)):
            envs.append(dict(zip(varnames, combo)))
    rnd = random.Random(7)
    for _ in range(samples):
        envs.append({v: rnd.choice([rnd.randint(-50, 50),
                                    rnd.uniform(-20, 20),
                                    rnd.randint(1, 10 ** 6)])
                     for v in varnames})
    tested = 0
    for env in envs:
        a_err = b_err = None
        try:
            a = evaluate(parse(left), env)
        except Exception as exc:  # noqa: BLE001
            a_err = type(exc).__name__
        try:
            b = evaluate(parse(right), env)
        except Exception as exc:  # noqa: BLE001
            b_err = type(exc).__name__
        tested += 1
        if (a_err is None) != (b_err is None):
            return False, {"env": env, "left_error": a_err,
                           "right_error": b_err}, tested
        if a_err is None:
            tol = 1e-9 * max(1.0, abs(a), abs(b))
            if abs(a - b) > tol:
                return False, {"env": env, "left": a, "right": b}, tested
    return True, None, tested
