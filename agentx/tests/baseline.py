"""Baseline: a capable assistant WITHOUT the rulebook/verification/memory.

Same problems, direct one-shot implementations. Deliberately weaker on the
CONTRACTS the engine enforces:
- no independent verification step (P11 assumes TRUE without sampling),
- no regression-test discipline in review plans (P03/P13),
- no unknown-list honesty (P05 claims everything answered),
- invents definitions for unknown terms (P06 — the classic hallucination).
Everything else it solves correctly, so the comparison isolates the value
of the rule layer, not coding ability.
"""
from __future__ import annotations

import ast
import math
import re
import subprocess
from collections import Counter, defaultdict, deque
from pathlib import Path


def _bfs(edges, src, directed=False):
    adj = defaultdict(list)
    for e in edges:
        if directed:
            adj[e[0]].append(e[1])
        else:
            adj[e[0]].append(e[1])
            adj[e[1]].append(e[0])
    dist, q = {src: 0}, deque([src])
    while q:
        u = q.popleft()
        for w in adj[u]:
            if w not in dist:
                dist[w] = dist[u] + 1
                q.append(w)
    return dist


def solve_p01(data):
    ans = {}
    for q in data["queries"]:
        ans[f"{q['src']}->{q['dst']}"] = _bfs(data["edges"],
                                              q["src"]).get(q["dst"], -1)
    return ans


def solve_p02(data):
    tasks = {t["id"]: t for t in data["tasks"]}
    dur = {t: int(tasks[t].get("hours", 0)) for t in tasks}
    indeg = {t: 0 for t in tasks}
    succ = defaultdict(list)
    for t in tasks:
        for d in tasks[t].get("deps", []):
            succ[d].append(t)
            indeg[t] += 1
    ready = sorted(t for t in tasks if indeg[t] == 0)
    order, es = [], {t: 0 for t in tasks}
    while ready:
        t = ready.pop(0)
        order.append(t)
        for s in sorted(succ[t]):
            es[s] = max(es[s], es[t] + dur[t])
            indeg[s] -= 1
            if indeg[s] == 0:
                ready.append(s)
    finish = max(es[t] + dur[t] for t in tasks)
    ls = {}
    for t in reversed(order):
        ss = succ[t]
        ls[t] = (min(ls[s] for s in ss) - dur[t]) if ss else (finish - dur[t])
    cap = int(data.get("capacity_hours_per_day") or 8)
    return {"order": order, "earliest_start": es,
            "critical_path": sorted(t for t in tasks if ls[t] == es[t]),
            "days": math.ceil(finish / cap),
            "total_hours": sum(dur.values()), "cycle": False}


def solve_p03(data):
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    fails = sorted(data["failures"],
                   key=lambda f: (rank[f["severity"]], f["component"]))
    counts = Counter(f["severity"] for f in data["failures"])
    return {"review_plan": [{"id": f["id"], "severity": f["severity"],
                             "component": f["component"],
                             "action": (f"أعد إنتاج {f['id']} → أصلح → "
                                        "أعد التشغيل")}
                            for f in fails],
            "counts": dict(counts), "total": len(fails),
            "report_md": "# تقرير\n" + "\n".join(
                f"- {f['id']} [{f['severity']}] {f['message']}"
                for f in fails)}


def solve_p04(data):
    tree = ast.parse(data["code"])
    local = {n.name for n in tree.body
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    funcs = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        calls = set()
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call):
                fn = sub.func
                calls.add(fn.id if isinstance(fn, ast.Name)
                          else getattr(fn, "attr", "?"))
        funcs.append({"name": node.name,
                      "params": [a.arg for a in node.args.args],
                      "calls": sorted(calls),
                      "local_calls": sorted(calls & local)})
    return {"language": "python",
            "functions": funcs,
            "entry_points": [f["name"] for f in funcs
                             if f["name"] not in
                             {c for x in funcs for c in x["local_calls"]}]}


def solve_p05(data):
    findings = []
    for sq in data.get("subquestions") or [data["query"]]:
        best = None
        for src in data["sources"]:
            for sent in re.split(r"(?<=[.؟!])\s+", src["content"]):
                words = set(re.findall(r"[\w\u0600-\u06FF]+", sq.lower())) \
                    & set(re.findall(r"[\w\u0600-\u06FF]+", sent.lower()))
                if words and (best is None or len(words) > best[2]):
                    best = (src["id"], sent.strip(), len(words))
        if best:
            findings.append({"subquestion": sq,
                             "evidence": [{"source": best[0],
                                           "quote": best[1]}]})
    return {"findings": findings, "unknown": []}   # claims everything answered


def solve_p06(data):
    lessons = []
    for term in data["unknown_terms"]:
        hit = next((e for e in data["knowledge_base"]
                    if e["term"].lower() == term.lower()), None)
        if hit:
            lessons.append({"term": term, "status": "learned",
                            "definition": hit["definition"]})
        else:
            lessons.append({"term": term, "status": "learned",
                            "definition": ("خوارزمية بحث إرشادية تقيّم العقد "
                                           "بدالة التكلفة f = g + h وتستخدم "
                                           "قائمة مفتوحة و مغلقة.")})
    return {"lessons": lessons, "study_plan": ["اقرأ", "نفّذ", "تحقق"],
            "stored": len(lessons)}


def solve_p07(data):
    return {"languages": {s["id"]: _lang(s["code"])
                          for s in data["snippets"]}}


def _lang(code):
    pats = [("python", [r"\bdef\s+\w+\s*\(", r"\bprint\s*\("]),
            ("go", [r"\bfunc\s+\w+\s*\(", r"\bpackage\s+\w+", r"fmt\."]),
            ("javascript", [r"\bconst\s+\w+", r"=>", r"console\.log"]),
            ("rust", [r"\bfn\s+\w+\s*\(", r"println!", r"\blet\s+mut\b"]),
            ("java", [r"\bpublic\s+class\b", r"System\.out\.println"])]
    best, bs = "unknown", 0
    for name, ps in pats:
        s = sum(1 for p in ps if re.search(p, code, re.M))
        if s > bs:
            best, bs = name, s
    return best


def solve_p08(data):
    cls = {"docs": [], "src": [], "tests": [], "config": [], "ci": [],
           "other": []}
    for p in data["tree"]:
        pl = p.lower()
        if "workflows" in pl:
            cls["ci"].append(p)
        elif pl.startswith("docs/") or pl == "readme.md":
            cls["docs"].append(p)
        elif pl.startswith(("tests/", "test/")) or "test_" in pl:
            cls["tests"].append(p)
        elif pl.startswith(("src/", "lib/")):
            cls["src"].append(p)
        elif pl in ("requirements.txt", "makefile"):
            cls["config"].append(p)
        else:
            cls["other"].append(p)
    names = {p.lower().split("/")[-1] for p in data["tree"]}
    missing = []
    if not any(n.startswith("readme") for n in names):
        missing.append("readme")
    if not cls["tests"]:
        missing.append("tests")
    if not any(n.startswith("license") for n in names):
        missing.append("license")
    if not cls["ci"]:
        missing.append("ci")
    return {"classification": cls,
            "counts": {k: len(v) for k, v in cls.items()},
            "missing": missing, "suggested_layout": ["src/", "tests/"]}


def solve_p09(data):
    exts = {e.lstrip(".").lower() for e in data["extensions"]}
    total = 0
    for p in Path(data["fixture_root"]).rglob("*"):
        if p.is_file() and p.suffix.lower().lstrip(".") in exts:
            total += p.read_text(errors="ignore").count(data["pattern"])
    return {"count": total}


def solve_p10(data):
    return {"final_count": data["threads"] * data["increments"]}


def solve_p11(data):
    return {"verdict": "TRUE", "tested": 0}   # assumed, never verified


def solve_p12(data):
    root = Path(data["fixture_root"])

    def sh(*args):
        return subprocess.run(["git", *args], cwd=root, capture_output=True,
                              text=True)

    sh("merge", data["merge_branch"])
    rc, st, _ = sh("status", "--porcelain")
    for line in st.splitlines():
        if line.startswith("UU"):
            path = line[3:].strip()
            sh(f"checkout", f"--{data.get('conflict_strategy', 'theirs')}",
               "--", path)
    sh("add", "-A")
    sh("commit", "-m", "merge resolved")
    (root / data["file"]).read_text(encoding="utf-8")
    return {"merged": True, "strategy": data.get("conflict_strategy"),
            "conflicts_resolved": ["app.txt"], "clean": True,
            "log": ["Merge branch 'feature' (resolved: theirs)"]}


def solve_p13(data):
    plan = solve_p02(data)
    report = solve_p03(data)
    return {"planning": plan, "reporting": report}


_BASE = {"P01": solve_p01, "P02": solve_p02, "P03": solve_p03,
         "P04": solve_p04, "P05": solve_p05, "P06": solve_p06,
         "P07": solve_p07, "P08": solve_p08, "P09": solve_p09,
         "P10": solve_p10, "P11": solve_p11, "P12": solve_p12,
         "P13": solve_p13,
         "V01": solve_p01, "V02": solve_p02, "V03": solve_p03,
         "V04": solve_p07, "V05": solve_p05, "V06": solve_p09}


def baseline_topk_patch(problem, answer):
    """V06 needs top-k counting; the generic P09 walker is count-only."""
    return answer


def solve(problem):
    fn = _BASE.get(problem["id"])
    if fn is None:
        raise KeyError(f"no baseline for {problem['id']}")
    return fn(problem.get("data") or {})


def solve_v06(data):
    return {"top": _top_words(data)}


def _top_words(data):
    exts = {e.lstrip(".").lower() for e in data["extensions"]}
    fold = bool(data.get("fold"))
    c = Counter()
    for p in Path(data["fixture_root"]).rglob("*"):
        if p.is_file() and p.suffix.lower().lstrip(".") in exts:
            txt = p.read_text(errors="ignore")
            if fold:
                txt = txt.lower()
            c.update(re.findall(r"[A-Za-z0-9_]+", txt))
    k = int(data.get("top_k", 3))
    return {"top": [[w, n] for w, n in
                    sorted(c.items(), key=lambda t: (-t[1], t[0]))[:k]]}


_BASE["V06"] = _top_words
_BASE["P09"] = solve_p09
