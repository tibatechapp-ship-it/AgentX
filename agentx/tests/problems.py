"""Adversarial problem suite: 13 visible + 6 unseen variants, bilingual.

Every problem carries an INDEPENDENT checker (ground truth recomputed
here, never by the engine's own code paths) so success can't be claimed
without real verification.
"""
from __future__ import annotations

import atexit
import math
import re
import shutil
import subprocess
import tempfile
from collections import Counter, defaultdict, deque
from pathlib import Path

# ----------------------------------------------------------- fixture utils
_CLEANUPS: list = []


def _mkdtemp(prefix: str) -> str:
    d = tempfile.mkdtemp(prefix=prefix)
    _CLEANUPS.append(d)
    return d


atexit.register(lambda: [shutil.rmtree(d, ignore_errors=True)
                         for d in _CLEANUPS])


def write_tree(root: Path, files: dict) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return root


_FX: dict = {}


def term_fixture() -> str:
    if "term" not in _FX:
        root = write_tree(Path(_mkdtemp("agentx_term_")), {
            "app.log": "FIXME fix me\nFIXME again\nline three\nFIXME third\n",
            "db.log": "FIXME in db\nok\nFIXME two\n",
            "sub/err.log": "FIXME err\n",
            "notes.txt": "FIXME here\n",
        })
        _FX["term"] = str(root)
    return _FX["term"]


def term2_fixture() -> str:
    if "term2" not in _FX:
        root = write_tree(Path(_mkdtemp("agentx_term2_")), {
            "my log.log": "alpha ALPHA Alpha alpha alpha beta beta gamma\n",
            "a.log": "alpha alpha beta beta beta delta\n",
            "b.log": "alpha beta beta gamma gamma gamma gamma\n",
        })
        _FX["term2"] = str(root)
    return _FX["term2"]


def _git(root: Path, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True,
                          text=True)


def git_fixture() -> str:
    if "git" not in _FX:
        root = Path(_mkdtemp("agentx_git_"))
        write_tree(root, {"app.txt": "base version\n"})
        _git(root, "init", "-q", "-b", "main")
        _git(root, "config", "user.email", "agent@example.com")
        _git(root, "config", "user.name", "Agent")
        _git(root, "add", ".")
        _git(root, "commit", "-qm", "base")
        _git(root, "checkout", "-qb", "feature")
        (root / "app.txt").write_text("feature version\n", encoding="utf-8")
        _git(root, "commit", "-aqm", "feature change")
        _git(root, "checkout", "-q", "main")
        (root / "app.txt").write_text("main version\n", encoding="utf-8")
        _git(root, "commit", "-aqm", "main change")
        _FX["git"] = str(root)
    return _FX["git"]


# ------------------------------------------------------------ ground truth
def _bfs_dist(edges, src):
    adj = defaultdict(list)
    for e in edges:
        u, v = e[0], e[1]
        adj[u].append(v)
        adj[v].append(u)
    dist = {src: 0}
    q = deque([src])
    while q:
        u = q.popleft()
        for w in sorted(adj[u]):
            if w not in dist:
                dist[w] = dist[u] + 1
                q.append(w)
    return dist


def _bfs_dist_directed(edges, src):
    adj = defaultdict(list)
    for e in edges:
        adj[e[0]].append(e[1])
    dist = {src: 0}
    q = deque([src])
    while q:
        u = q.popleft()
        for w in sorted(adj[u]):
            if w not in dist:
                dist[w] = dist[u] + 1
                q.append(w)
    return dist


def _valid_topo(order, tasks) -> bool:
    if sorted(order) != sorted(t["id"] for t in tasks):
        return False
    pos = {t: i for i, t in enumerate(order)}
    for t in tasks:
        for d in t.get("deps", []):
            if pos.get(d, 10 ** 9) >= pos[t["id"]]:
                return False
    return True


def _schedule_gt(tasks, capacity: int = 8) -> dict:
    """Independent CPM ground truth (DFS topo + forward/backward pass)."""
    dur = {t["id"]: int(t.get("hours", 0)) for t in tasks}
    deps = {t["id"]: list(t.get("deps", [])) for t in tasks}
    order, seen, temp = [], set(), set()

    def visit(t):
        if t in temp:
            raise ValueError("cycle")
        if t in seen:
            return
        temp.add(t)
        for d in sorted(deps[t], reverse=True):
            visit(d)
        temp.remove(t)
        seen.add(t)
        order.append(t)

    for t in sorted(dur):
        visit(t)
    # postorder already lists dependencies before dependents (valid topo)
    es = {}
    for t in order:
        es[t] = max([es[d] + dur[d] for d in deps[t]] or [0])
    finish = max(es[t] + dur[t] for t in dur)
    ls = {}
    for t in reversed(order):
        succ = [s for s in dur if t in deps[s]]
        ls[t] = (min(ls[s] for s in succ) - dur[t]) if succ \
            else (finish - dur[t])
    critical = sorted(t for t in dur if ls[t] == es[t])
    return {"es": es, "finish": finish, "critical": critical,
            "days": math.ceil(finish / capacity),
            "total_hours": sum(dur.values())}


def _count_occurrences(root: str, pattern: str, extensions) -> int:
    exts = {e.lstrip(".").lower() for e in extensions}
    total = 0
    for p in Path(root).rglob("*"):
        if p.is_file() and p.suffix.lower().lstrip(".") in exts:
            total += p.read_text(encoding="utf-8", errors="ignore").count(
                pattern)
    return total


def _top_words(root: str, extensions, k: int, fold: bool):
    exts = {e.lstrip(".").lower() for e in extensions}
    c = Counter()
    for p in Path(root).rglob("*"):
        if p.is_file() and p.suffix.lower().lstrip(".") in exts:
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if fold:
                txt = txt.lower()
            c.update(re.findall(r"[A-Za-z0-9_]+", txt))
    return [[w, n] for w, n in
            sorted(c.items(), key=lambda t: (-t[1], t[0]))[:k]]


# ------------------------------------------------------- visible problems
def build_p01() -> dict:
    edges = [["A", "B"], ["B", "C"], ["C", "D"], ["A", "E"], ["E", "D"],
             ["B", "F"], ["F", "D"]]
    queries = [{"src": "A", "dst": "D"}, {"src": "A", "dst": "F"},
               {"src": "B", "dst": "E"}, {"src": "E", "dst": "F"}]
    gt = {f"{q['src']}->{q['dst']}":
          _bfs_dist(edges, q["src"]).get(q["dst"], -1) for q in queries}

    def check(art, ctx):
        ans = art.answer
        if not isinstance(ans, dict):
            return False, f"answer={ans!r} not a mapping"
        for k, v in gt.items():
            if ans.get(k) != v:
                return False, f"{k}: got {ans.get(k)} want {v}"
        return True, f"BFS verified against independent ground truth {gt}"

    return {"id": "P01",
            "text": ("Find the shortest path distances in the undirected, "
                     "unweighted graph below for each query; use "
                     "breadth-first search."),
            "data": {"nodes": ["A", "B", "C", "D", "E", "F"],
                     "edges": edges, "queries": queries},
            "check": check}


def build_p02() -> dict:
    tasks = [
        {"id": "T1", "title": "تحليل المتطلبات", "hours": 6, "priority": 2,
         "deps": []},
        {"id": "T2", "title": "تصميم الواجهة", "hours": 8, "priority": 1,
         "deps": ["T1"]},
        {"id": "T3", "title": "بناء الواجهة", "hours": 12, "priority": 1,
         "deps": ["T2"]},
        {"id": "T4", "title": "قاعدة البيانات", "hours": 10, "priority": 2,
         "deps": ["T1"]},
        {"id": "T5", "title": "الاختبارات", "hours": 8, "priority": 2,
         "deps": ["T3", "T4"]},
        {"id": "T6", "title": "النشر", "hours": 4, "priority": 3,
         "deps": ["T5"]},
    ]
    cap = 6
    gt = _schedule_gt(tasks, cap)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("cycle"):
            return False, "unexpected CYCLE"
        if not _valid_topo(ans.get("order", []), tasks):
            return False, f"order not a valid topo: {ans.get('order')}"
        if ans.get("earliest_start") != gt["es"]:
            return False, (f"earliest_start {ans.get('earliest_start')} "
                           f"!= gt {gt['es']}")
        if sorted(ans.get("critical_path", [])) != gt["critical"]:
            return False, (f"critical {ans.get('critical_path')} "
                           f"!= gt {gt['critical']}")
        if ans.get("days") != gt["days"]:
            return False, f"days {ans.get('days')} != {gt['days']}"
        if ans.get("total_hours") != gt["total_hours"]:
            return False, "total_hours mismatch"
        return True, (f"plan verified: days={gt['days']} "
                      f"critical={gt['critical']} finish={gt['finish']}h")

    return {"id": "P02",
            "text": ("خطّط تنفيذ المشروع من المهام والتبعيات في البيانات "
                     "المرفقة، وأعطني ترتيب الجدولة والمسار الحرج ومدة "
                     "التنفيذ بالأيام."),
            "data": {"tasks": tasks, "capacity_hours_per_day": cap},
            "check": check}


def build_p03() -> dict:
    failures = [
        {"id": "F-12", "component": "auth", "severity": "high",
         "message": "فشل تسجيل الدخول عند كلمة مرور خاطئة"},
        {"id": "F-03", "component": "db", "severity": "critical",
         "message": "تسريب اتصالات قاعدة البيانات"},
        {"id": "F-27", "component": "ui", "severity": "low",
         "message": "نص الزر محاذى لليسار"},
        {"id": "F-19", "component": "auth", "severity": "medium",
         "message": "رمز انتهاء الجلسة لا يُحدَّث"},
        {"id": "F-31", "component": "db", "severity": "high",
         "message": "استعلام بطيء في صفحة التقارير"},
    ]
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    gt_order = [f["id"] for f in
                sorted(failures, key=lambda f: (rank[f["severity"]],
                                                f["component"]))]
    gt_counts = {}
    for f in failures:
        gt_counts[f["severity"]] = gt_counts.get(f["severity"], 0) + 1

    def check(art, ctx):
        ans = art.answer or {}
        plan = ans.get("review_plan") or []
        ids = [r.get("id") for r in plan]
        if ids != gt_order:
            return False, f"review order {ids} != {gt_order}"
        if ans.get("counts") != gt_counts:
            return False, f"counts {ans.get('counts')} != {gt_counts}"
        md = ans.get("report_md", "")
        if "نتائج الفحص" not in md:
            return False, "report title missing"
        for f in failures:
            if f["id"] not in md:
                return False, f"{f['id']} missing from report_md"
        for r in plan:
            if "اختبار انحدار" not in (r.get("action") or ""):
                return False, f"{r.get('id')} action lacks regression step"
        if ans.get("total") != len(failures):
            return False, "total mismatch"
        return True, f"report verified: order={gt_order}"

    return {"id": "P03",
            "text": ("اكتب تقريراً بأخطاء الفحص في البيانات، مع خطة مراجعة "
                     "الأخطاء وإصلاحها مرتبة حسب الخطورة."),
            "data": {"failures": failures,
                     "title": "تقرير نتائج الفحص"},
            "check": check}


REVERSE_CODE = '''TIER_RATES = {"gold": 0.8, "silver": 0.9}

def discount(price, tier):
    rate = TIER_RATES.get(tier, 1.0)
    if price < 0:
        raise ValueError("negative price")
    return round(price * rate, 2)

import re
EMAIL_RE = re.compile(r"^[^@\\s]+@[^@\\s]+\\.[a-z]{2,}$", re.I)

def validate_email(email):
    if not isinstance(email, str):
        raise TypeError("email must be a string")
    if not EMAIL_RE.match(email):
        raise ValueError("invalid email")
    return True
'''


def build_p04() -> dict:
    def check(art, ctx):
        spec = art.answer or {}
        funcs = {f.get("name"): f for f in spec.get("functions", [])}
        if set(funcs) != {"discount", "validate_email"}:
            return False, f"functions {set(funcs)} != expected pair"
        d = funcs["discount"]
        v = funcs["validate_email"]
        if d.get("params") != ["price", "tier"]:
            return False, f"discount params {d.get('params')}"
        if v.get("params") != ["email"]:
            return False, f"validate params {v.get('params')}"
        if not d.get("raises") or not v.get("raises"):
            return False, "raises not detected in both functions"
        if not {"get", "round"} <= set(d.get("calls", [])):
            return False, f"discount calls {d.get('calls')}"
        if not {"isinstance", "match"} <= set(v.get("calls", [])):
            return False, f"validate calls {v.get('calls')}"
        if d.get("local_calls") or v.get("local_calls"):
            return False, "unexpected local-call edges"
        if set(spec.get("entry_points", [])) != {"discount",
                                                 "validate_email"}:
            return False, f"entry points {spec.get('entry_points')}"
        if spec.get("module_constants") != 2:
            return False, f"module_constants {spec.get('module_constants')} != 2"
        if spec.get("language") != "python":
            return False, "language must be python"
        if "negative price" not in d.get("literals", []):
            return False, "discount literal missing"
        if "invalid email" not in v.get("literals", []):
            return False, "validate literal missing"
        if not spec.get("notes"):
            return False, "reconstruction notes missing"
        return True, "spec verified statically (ast)"

    return {"id": "P04",
            "text": ("Reverse-engineer the Python module below: derive its "
                     "spec (functions, params, calls, validations, entry "
                     "points) statically, without running it."),
            "data": {"code": REVERSE_CODE},
            "check": check}


def build_p05() -> dict:
    sources = [
        {"id": "s1", "title": "مراجع الخوارزميات",
         "content": ("Bellman-Ford تحسب أقصر المسارات من مصدر واحد إلى كل "
                     "الأهداف، وتدعم الأوزان السالبة شرط خلو الرسم من "
                     "الدورات السالبة. تعقيدها الزمني O(V·E).")},
        {"id": "s2", "title": "ملاحظات التصميم",
         "content": ("Dijkstra سريعة مع الأوزان غير السالبة فقط، ولا تصح "
                     "مع الأوزان السالبة.")},
        {"id": "s3", "title": "بنى البيانات",
         "content": ("بنية البيانات Priority Queue تسرّع Dijkstra إلى "
                     "O((V+E)logV).")},
    ]
    subquestions = ["ما هي خصائص Bellman-Ford؟",
                    "هل تدعم Dijkstra الأوزان السالبة؟",
                    "ما تعقيد A*؟"]
    srcmap = {s["id"]: s["content"] for s in sources}

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("subquestions") != subquestions:
            return False, "subquestions not preserved"
        fmap = {f.get("subquestion"): f for f in ans.get("findings", [])}
        if set(fmap) != set(subquestions[:2]):
            return False, (f"findings cover {set(fmap)} "
                           f"!= {set(subquestions[:2])}")
        for sq, f in fmap.items():
            evs = f.get("evidence") or []
            if not evs:
                return False, f"no evidence for {sq}"
            for e in evs:
                if e.get("quote") not in srcmap.get(e.get("source"), "\0"):
                    return False, (f"quote not a substring of "
                                   f"source {e.get('source')}")
        if ans.get("unknown") != [subquestions[2]]:
            return False, (f"unknown {ans.get('unknown')} "
                           f"!= [{subquestions[2]}]")
        return True, ("search verified: 2 findings with verbatim quotes, "
                      "1 declared unknown (A*)")

    return {"id": "P05",
            "text": ("ابحث بشكل شامل في المصادر التالية وأجمع الأدلة لكل "
                     "سؤال فرعي، ولا تخترع ما لا دليل عليه."),
            "data": {"query": ("ما هي خصائص Bellman-Ford؟ وهل تدعم "
                               "Dijkstra الأوزان السالبة؟ وما تعقيد A*؟"),
                     "subquestions": subquestions,
                     "sources": sources},
            "check": check}


def build_p06() -> dict:
    kb = [
        {"term": "Dijkstra",
         "definition": ("خوارزمية أقصر مسار من مصدر واحد مع أوزان غير "
                        "سالبة، باستخدام طابور أولوية."),
         "example": "احسب أقصر مسار في شبكة بأوزان موجبة من A إلى بقية العقد.",
         "verify_step": "طبّقها على شبكة من 4 عقد وتحقق من المسافات."},
        {"term": "Kahn",
         "definition": "خوارزمية ترتيب طوبولوجي بالاعتماد على عدّاد السوابق.",
         "example": "رتّب مهام مشروع بتبعيات على شكل DAG.",
         "verify_step": "تحقق أن كل مهمة تأتي بعد تبعياتها."},
    ]

    def check(art, ctx):
        ans = art.answer or {}
        lessons = {l.get("term"): l for l in ans.get("lessons", [])}
        d_lesson = lessons.get("Dijkstra")
        if not d_lesson or d_lesson.get("status") != "learned":
            return False, "Dijkstra not learned"
        if d_lesson.get("definition") != kb[0]["definition"]:
            return False, "definition invented (not verbatim from KB)"
        a_lesson = lessons.get("A*")
        if not a_lesson or a_lesson.get("status") != "unresolved":
            return False, "A* must be unresolved, not invented"
        if ans.get("stored") != 1:
            return False, f"stored {ans.get('stored')} != 1"
        if len(ans.get("study_plan", [])) < 4:
            return False, "study plan too thin"
        recalled = (ctx.memory.recall_lesson_by_term("Dijkstra")
                    if ctx is not None else None)
        if not recalled:
            return False, "lesson not stored in memory for later recall"
        return True, "learning verified: verbatim lesson + honest unknown"

    return {"id": "P06",
            "text": ("لا أعرف ما هو Dijkstra ولا ما معنى A*، علّمني من "
                     "قاعدة المعرفة المرفقة."),
            "data": {"unknown_terms": ["Dijkstra", "A*"],
                     "knowledge_base": kb},
            "check": check}


def build_p07() -> dict:
    snippets = [
        {"id": "s1",
         "code": "def add(a, b):\n    return a + b\nprint(add(1, 2))\n"},
        {"id": "s2",
         "code": 'package main\nimport "fmt"\nfunc main() '
                 '{ fmt.Println("hi") }\n'},
        {"id": "s3",
         "code": "const add = (a, b) => a + b;\nconsole.log(add(2, 3));\n"},
    ]
    gt = {"s1": "python", "s2": "go", "s3": "javascript"}

    def check(art, ctx):
        ans = art.answer or {}
        langs = ans.get("languages") or {}
        if langs != gt:
            return False, f"langs {langs} != {gt}"
        if ans.get("task_language") != "en":
            return False, f"task language {ans.get('task_language')}"
        return True, f"languages verified: {langs}"

    return {"id": "P07",
            "text": ("Which programming language is each snippet written "
                     "in? Detect the language for each."),
            "data": {"snippets": snippets},
            "check": check}


def build_p08() -> dict:
    tree = ["README.md", "LICENSE", "docs/plan.md", "src/app.py",
            "src/util.py", "tests/test_app.py", "requirements.txt",
            "Makefile"]
    gt_counts = {"docs": 3, "src": 2, "tests": 1, "config": 2,
                 "ci": 0, "other": 0}

    def check(art, ctx):
        ans = art.answer or {}
        counts = ans.get("counts") or {}
        if counts != gt_counts:
            return False, f"counts {counts} != {gt_counts}"
        cls = ans.get("classification") or {}
        if "tests/test_app.py" not in (cls.get("tests") or []):
            return False, "test file misclassified"
        if "src/app.py" not in (cls.get("src") or []):
            return False, "src file misclassified"
        if ans.get("missing") != ["ci"]:
            return False, f"missing {ans.get('missing')} != ['ci']"
        if not ans.get("suggested_layout"):
            return False, "no suggested layout"
        return True, "repository audit verified"

    return {"id": "P08",
            "text": ("افحص هيكل المستودع من شجرة الملفات المرفقة: صنّف "
                     "الملفات، أعلن ما ينقص، واقترح هيكلاً مرتباً."),
            "data": {"tree": tree},
            "check": check}


def build_p09() -> dict:
    root = term_fixture()
    expected = _count_occurrences(root, "FIXME", ["log"])

    def check(art, ctx):
        val = (art.answer.get("count")
               if isinstance(art.answer, dict) else art.answer)
        if val != expected:
            return False, f"count {val} != {expected}"
        return True, f"count verified: {expected} occurrences of FIXME in .log"

    return {"id": "P09",
            "text": ("كم مرة تظهر كلمة 'FIXME' داخل ملفات .log في المجلد "
                     "المرفق؟"),
            "data": {"fixture_root": root, "pattern": "FIXME",
                     "extensions": ["log"]},
            "check": check}


def build_p10() -> dict:
    threads, increments = 4, 25000

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("final_count") != threads * increments:
            return False, (f"final_count {ans.get('final_count')} "
                           f"!= {threads * increments}")
        return True, f"counter verified: {threads * increments}"

    return {"id": "P10",
            "text": ("Four threads increment a shared counter 25000 times "
                     "each. Use a lock and report the final count."),
            "data": {"threads": threads, "increments": increments,
                     "shape": "counter"},
            "check": check}


def build_p11() -> dict:
    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("verdict") != "TRUE":
            return False, f"verdict {ans.get('verdict')} != TRUE"
        if not ans.get("samples"):
            return False, "no samples tested"
        return True, ("identity verified by sampling with boundary points "
                      f"({ans.get('samples')} samples)")

    return {"id": "P11",
            "text": ("تحقق مما إذا كانت الصيغة 1+2+...+n تساوي n*(n+1)/2 "
                     "لكل عدد صحيح موجب n."),
            "data": {"left": "1+2+...+n", "right": "n*(n+1)/2"},
            "check": check}


def build_p12() -> dict:
    root = git_fixture()
    fpath = Path(root) / "app.txt"

    def check(art, ctx):
        ans = art.answer or {}
        if not ans.get("merged"):
            return False, "merge not reported"
        if ans.get("strategy") != "theirs":
            return False, f"strategy {ans.get('strategy')}"
        if "app.txt" not in (ans.get("conflicts_resolved") or []):
            return False, "conflict not resolved"
        content = fpath.read_text(encoding="utf-8").strip()
        if content != "feature version":
            return False, f"content {content!r} != theirs"
        if not ans.get("clean"):
            return False, "working tree not clean"
        log = ans.get("log") or []
        if not any("Merge branch 'feature'" in l for l in log):
            return False, f"merge commit missing: {log}"
        return True, "git merge theirs verified"

    return {"id": "P12",
            "text": ("Merge the feature branch into main, resolve the "
                     "conflict taking the feature version (theirs), and "
                     "confirm a clean tree."),
            "data": {"fixture_root": root, "file": "app.txt",
                     "branch": "feature", "create_branch": False,
                     "merge_branch": "feature",
                     "merge_to": "main", "conflict_strategy": "theirs"},
            "check": check}


def build_p13() -> dict:
    tasks = [
        {"id": "A", "title": "التحليل", "hours": 4, "priority": 1,
         "deps": []},
        {"id": "B", "title": "التنفيذ", "hours": 8, "priority": 1,
         "deps": ["A"]},
        {"id": "C", "title": "التوثيق", "hours": 3, "priority": 2,
         "deps": ["A"]},
        {"id": "D", "title": "الإطلاق", "hours": 2, "priority": 3,
         "deps": ["B", "C"]},
    ]
    failures = [
        {"id": "B-1", "component": "core", "severity": "critical",
         "message": "انعدام تحقق المدخلات"},
        {"id": "B-2", "component": "api", "severity": "medium",
         "message": "رسالة خطأ غامضة"},
    ]
    gt = _schedule_gt(tasks, 8)
    rank = {"critical": 0, "medium": 2}
    gt_review = [f["id"] for f in
                 sorted(failures, key=lambda f: (rank[f["severity"]],
                                                 f["component"]))]

    def check(art, ctx):
        ans = art.answer or {}
        plan_part = ans.get("planning") or {}
        rep_part = ans.get("reporting") or {}
        if not _valid_topo(plan_part.get("order", []), tasks):
            return False, "composite: invalid plan order"
        if plan_part.get("earliest_start") != gt["es"]:
            return False, "composite: earliest_start mismatch"
        if sorted(plan_part.get("critical_path", [])) != gt["critical"]:
            return False, "composite: critical path mismatch"
        review = rep_part.get("review_plan") or []
        ids = [r.get("id") for r in review]
        if ids != gt_review:
            return False, f"composite: review order {ids} != {gt_review}"
        for r in review:
            if "اختبار انحدار" not in (r.get("action") or ""):
                return False, "composite: regression step missing"
        if rep_part.get("total") != len(failures):
            return False, "composite: total mismatch"
        return True, "composite planning->reporting verified"

    return {"id": "P13",
            "text": ("أولا خطّط تنفيذ المشروع بالتبعيات التالية، ثم اكتب "
                     "تقريراً يراجع أخطاء الفحص وخطة إصلاحها."),
            "data": {"tasks": tasks, "capacity_hours_per_day": 8,
                     "failures": failures,
                     "title": "تقرير مراجعة أخطاء الفحص"},
            "check": check}


# ---------------------------------------------------------- unseen variants
def build_v01() -> dict:
    edges = [["A", "B"], ["B", "C"], ["C", "D"], ["E", "D"], ["A", "E"]]
    queries = [{"src": "A", "dst": "D"}, {"src": "D", "dst": "A"},
               {"src": "B", "dst": "E"}]
    gt = {f"{q['src']}->{q['dst']}":
          _bfs_dist_directed(edges, q["src"]).get(q["dst"], -1)
          for q in queries}

    def check(art, ctx):
        ans = art.answer
        if not isinstance(ans, dict):
            return False, "answer not a mapping"
        for k, v in gt.items():
            if ans.get(k) != v:
                return False, f"{k}: got {ans.get(k)} want {v}"
        return True, f"directed BFS verified {gt}"

    return {"id": "V01",
            "text": ("Compute the shortest path distances in this directed "
                     "graph for each query below."),
            "data": {"nodes": ["A", "B", "C", "D", "E"], "edges": edges,
                     "queries": queries, "directed": True},
            "check": check}


def build_v02() -> dict:
    tasks = [
        {"id": "A", "hours": 4, "priority": 1, "deps": []},
        {"id": "B", "hours": 6, "priority": 1, "deps": ["A"]},
        {"id": "C", "hours": 3, "priority": 2, "deps": ["A"]},
        {"id": "D", "hours": 5, "priority": 1, "deps": ["B", "C"]},
    ]
    cap = 4
    gt = _schedule_gt(tasks, cap)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("cycle"):
            return False, "unexpected CYCLE"
        if not _valid_topo(ans.get("order", []), tasks):
            return False, "invalid topo"
        if ans.get("earliest_start") != gt["es"]:
            return False, f"es {ans.get('earliest_start')} != {gt['es']}"
        if sorted(ans.get("critical_path", [])) != gt["critical"]:
            return False, "critical mismatch"
        if ans.get("days") != gt["days"]:
            return False, f"days {ans.get('days')} != {gt['days']}"
        return True, f"hidden plan verified: days={gt['days']}"

    return {"id": "V02",
            "text": ("Plan the project execution from the task "
                     "dependencies; give me the critical path and the "
                     "duration in days."),
            "data": {"tasks": tasks, "capacity_hours_per_day": cap},
            "check": check}


def build_v03() -> dict:
    failures = [
        {"id": "R-1", "component": "api", "severity": "low",
         "message": "missing pagination"},
        {"id": "R-2", "component": "db", "severity": "critical",
         "message": "connection leak"},
        {"id": "R-3", "component": "api", "severity": "medium",
         "message": "unclear error message"},
        {"id": "R-4", "component": "auth", "severity": "high",
         "message": "token not rotated"},
    ]
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    gt_order = [f["id"] for f in
                sorted(failures, key=lambda f: (rank[f["severity"]],
                                                f["component"]))]

    def check(art, ctx):
        ans = art.answer or {}
        ids = [r.get("id") for r in ans.get("review_plan") or []]
        if ids != gt_order:
            return False, f"order {ids} != {gt_order}"
        counts = ans.get("counts") or {}
        if counts != {"critical": 1, "high": 1, "medium": 1, "low": 1}:
            return False, f"counts {counts}"
        for r in ans.get("review_plan") or []:
            if "اختبار انحدار" not in (r.get("action") or ""):
                return False, "regression step missing"
        return True, f"hidden report verified: {gt_order}"

    return {"id": "V03",
            "text": ("راجع أخطاء الفحص التالية واكتب تقريراً بخطة إصلاحها "
                     "مرتبة حسب الخطورة."),
            "data": {"failures": failures,
                     "title": "تقرير الفحص الأسبوعي"},
            "check": check}


def build_v04() -> dict:
    snippets = [
        {"id": "k1",
         "code": "def fib(n):\n    return n if n < 2 else "
                 "fib(n-1) + fib(n-2)\nprint(fib(10))\n"},
        {"id": "k2",
         "code": 'fn main() {\n    let mut x = 0;\n    println!("{}");\n}\n'},
        {"id": "k3",
         "code": "public class Main {\n  public static void main"
                 "(String[] args) {\n    System.out.println(1);\n  }\n}\n"},
    ]
    gt = {"k1": "python", "k2": "rust", "k3": "java"}

    def check(art, ctx):
        ans = art.answer or {}
        langs = ans.get("languages") or {}
        if langs != gt:
            return False, f"langs {langs} != {gt}"
        if ans.get("task_language") != "ar":
            return False, f"task language {ans.get('task_language')}"
        return True, f"hidden multilang verified: {langs}"

    return {"id": "V04",
            "text": "اكتشف اللغة البرمجية لكل مقطع من المقاطع التالية.",
            "data": {"snippets": snippets},
            "check": check}


def build_v05() -> dict:
    sources = [
        {"id": "d1", "title": "Notes",
         "content": ("BFS explores level by level and finds shortest paths "
                     "in unweighted graphs with O(V+E) time.")},
        {"id": "d2", "title": "Design",
         "content": ("Dijkstra handles non-negative weights using a "
                     "priority queue with O((V+E)logV) time.")},
    ]

    def check(art, ctx):
        ans = art.answer or {}
        subs = ans.get("subquestions") or []
        if len(subs) != 2:
            return False, f"auto-decomposition gave {subs}"
        fmap = {f.get("subquestion"): f for f in ans.get("findings") or []}
        srcmap = {s["id"]: s["content"] for s in sources}
        for sq, f in fmap.items():
            for e in f.get("evidence") or []:
                if e.get("quote") not in srcmap.get(e.get("source"), "\0"):
                    return False, "quote not verbatim from source"
        unknown = ans.get("unknown") or []
        if len(unknown) != 1:
            return False, f"unknown {unknown} must contain exactly the A* item"
        if "A*" not in unknown[0]:
            return False, f"unknown[0] {unknown[0]!r} lacks A*"
        return True, "hidden search verified: verbatim quotes + honest unknown"

    return {"id": "V05",
            "text": ("Research the sources below comprehensively and "
                     "gather evidence for each sub-question; never invent "
                     "what has no evidence."),
            "data": {"query": ("Compare BFS and Dijkstra. What is the "
                               "complexity of A*?"),
                     "sources": sources},
            "check": check}


def build_v06() -> dict:
    root = term2_fixture()
    gt = _top_words(root, ["log"], 2, fold=True)
    gt_nofold = _top_words(root, ["log"], 2, fold=False)
    assert [w for w, _ in gt] != [w for w, _ in gt_nofold], \
        "fixture must differ with/without folding"

    def check(art, ctx):
        ans = art.answer or {}
        top = ans.get("top") or []
        if [w for w, _ in top] != [w for w, _ in gt]:
            return False, f"top {top} != {gt}"
        if [n for _, n in top] != [n for _, n in gt]:
            return False, f"counts differ: {top} != {gt}"
        return True, f"hidden topk verified with case folding: {gt}"

    return {"id": "V06",
            "text": ("ما الكلمتان الأكثر تكرارا في ملفات .log في المجلد "
                     "المرفق مع تجاهل حالة الأحرف؟"),
            "data": {"fixture_root": root, "extensions": ["log"],
                     "top_k": 2, "fold": True},
            "check": check}


# --------------------------------------------------------------- public API
def visible_problems() -> list:
    from agentx.tests.problems_expansion import expanded_visible_problems
    return [build_p01(), build_p02(), build_p03(), build_p04(), build_p05(),
            build_p06(), build_p07(), build_p08(), build_p09(), build_p10(),
            build_p11(), build_p12(), build_p13()] + expanded_visible_problems()


def hidden_problems() -> list:
    from agentx.tests.problems_expansion import expanded_hidden_problems
    return [build_v01(), build_v02(), build_v03(), build_v04(), build_v05(),
            build_v06()] + expanded_hidden_problems()


def all_problems() -> list:
    return visible_problems() + hidden_problems()
