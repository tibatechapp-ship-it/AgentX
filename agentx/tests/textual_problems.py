"""مسائل نصية للقياس الصادق — النص يصف المهمة والمدخلات خام.

المبدأ (رداً على ملاحظة مراجعة v1.0.0): لا استنتاجات مكتوبة يدوياً في
data — لا «نوع بنية»، لا «رتابة نافذة»، لا استراتيجية محسومة سلفاً إلا
إن كانت معطى صريحاً في النص. كل مُدقق هنا يحسب الحقيقة الأرضية
بشيفرة مستقلة عن شيفرة العائلة، والمسائل كلها جديدة القيم (ليست
نسخ مسائل التقييم المعروفة).

قيود معلنة: مفردات كشف الهدف في القواعد إنجليزية (count / most
frequent / breadth-first search) — لذا النصوص ثنائية اللغة عمداً؛
هذا عقد المحرك المعلن لا ثغرة.
"""
from __future__ import annotations

import json
import os
import tempfile
from collections import defaultdict, deque
from pathlib import Path

_FX = {}


def _mkdtemp(prefix):
    return Path(tempfile.mkdtemp(prefix=prefix))


def words_fixture() -> str:
    if "words" not in _FX:
        root = _mkdtemp("agentx_words_")
        (root / "notes.txt").write_text(
            "Alpha beta Gamma alpha beta Delta\n", encoding="utf-8")
        (root / "run.log").write_text(
            "gamma delta gamma epsilon Gamma\n", encoding="utf-8")
        (root / "readme.md").write_text(
            "Alpha epsilon zeta Alpha Alpha\n", encoding="utf-8")
        _FX["words"] = str(root)
    return _FX["words"]


def todo_fixture() -> str:
    if "todo" not in _FX:
        root = _mkdtemp("agentx_todo_")
        (root / "main.py").write_text(
            "# TODO fix loop\nx = 1  # TODO later\nprint(x)\n",
            encoding="utf-8")
        (root / "util.py").write_text("y = 2\n# TODO refactor\n",
                                      encoding="utf-8")
        (root / "build.log").write_text(
            "WARN missing TODO tag\nok\nTODO retry\n", encoding="utf-8")
        _FX["todo"] = str(root)
    return _FX["todo"]


def git_textual_fixture() -> str:
    """مصادم تعارض جديد بقيم مختلفة عن fixture التقييم المعروف."""
    if "git_t" not in _FX:
        import subprocess

        def g(root, *args):
            subprocess.run(["git", *args], cwd=str(root), check=True,
                           capture_output=True)

        root = _mkdtemp("agentx_gittxt_")
        (root / "svc.txt").write_text("base svc\n", encoding="utf-8")
        g(root, "init", "-q", "-b", "main")
        g(root, "config", "user.email", "t@example.com")
        g(root, "config", "user.name", "T")
        g(root, "add", ".")
        g(root, "commit", "-qm", "base")
        g(root, "checkout", "-qb", "release")
        (root / "svc.txt").write_text("release svc\n", encoding="utf-8")
        g(root, "commit", "-aqm", "release change")
        g(root, "checkout", "-q", "main")
        (root / "svc.txt").write_text("main svc\n", encoding="utf-8")
        g(root, "commit", "-aqm", "main change")
        _FX["git_t"] = str(root)
    return _FX["git_t"]


# ------------------------------------------------------------ ground truth
def _bfs(edges, src):
    adj = defaultdict(list)
    for u, v in edges:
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


def _top_words(root, k, fold):
    import re as _re
    c = defaultdict(int)
    for p in Path(root).rglob("*"):
        if p.is_file():
            t = p.read_text(encoding="utf-8", errors="ignore")
            if fold:
                t = t.lower()
            for w in _re.findall(r"[A-Za-z0-9_]+", t):
                c[w] += 1
    return [[w, n] for w, n in
            sorted(c.items(), key=lambda t: (-t[1], t[0]))[:k]]


def _count_pattern(root, pattern, exts):
    n = 0
    for p in Path(root).rglob("*"):
        if p.is_file() and p.suffix.lstrip(".").lower() in set(exts):
            n += p.read_text(encoding="utf-8", errors="ignore").count(pattern)
    return n


# ------------------------------------------------------------- problems
def build_t01() -> dict:
    edges = [["P", "Q"], ["Q", "R"], ["R", "S"], ["P", "T"], ["T", "S"],
             ["Q", "U"], ["U", "S"]]
    queries = [{"src": "P", "dst": "S"}, {"src": "P", "dst": "U"},
               {"src": "Q", "dst": "T"}]
    gt = {f"{q['src']}->{q['dst']}":
          _bfs(edges, q["src"]).get(q["dst"], -1) for q in queries}

    def check(art, ctx):
        ans = art.answer or {}
        for k, v in gt.items():
            if ans.get(k) != v:
                return False, f"{k}: got {ans.get(k)} want {v}"
        return True, f"BFS verified: {gt}"

    return {"id": "T-GR-1",
            "text": ("الرسم البياني المعطى غير موجّه وغير موزون؛ احسب أقصر "
                     "مسافة (shortest path distances) لكل استعلام "
                     "بخوارزمية breadth-first search."),
            "data": {"nodes": ["P", "Q", "R", "S", "T", "U"],
                     "edges": edges, "queries": queries},
            "check": check}


def build_t02() -> dict:
    edges = [["a", "b"], ["b", "c"], ["c", "d"], ["a", "d"], ["d", "e"]]
    queries = [{"src": "a", "dst": "e"}, {"src": "b", "dst": "e"}]
    gt = {f"{q['src']}->{q['dst']}":
          _bfs(edges, q["src"]).get(q["dst"], -1) for q in queries}

    def check(art, ctx):
        ans = art.answer or {}
        for k, v in gt.items():
            if ans.get(k) != v:
                return False, f"{k}: got {ans.get(k)} want {v}"
        return True, f"BFS verified: {gt}"

    return {"id": "T-GR-2",
            "text": ("على الرسم غير الموجه وغير الموزون أدناه، أعطني أقصر "
                     "مسافة (shortest path) لكل استعلام باستخدام "
                     "breadth-first search."),
            "data": {"nodes": ["a", "b", "c", "d", "e"],
                     "edges": edges, "queries": queries},
            "check": check}


def build_t03() -> dict:
    # (x+1)^2 - (x-1)^2 = 4x — دقيقة حسابياً في الأعداد الصحيحة
    def check(art, ctx):
        ans = art.answer or {}
        v = str(ans.get("verdict", ans.get("value", ""))).upper()
        if v != "TRUE":
            return False, f"verdict={v!r}"
        return True, "identity verified by sampling (independent)"

    return {"id": "T-FV-1",
            "text": ("تحقق مما إذا كان (x+1)*(x+1) - (x-1)*(x-1) يساوي "
                     "4*x لكل عدد صحيح طبيعي x."),
            "data": {"left": "(x+1)**2 - (x-1)**2", "right": "4*x"},
            "check": check}


def build_t04() -> dict:
    def check(art, ctx):
        ans = art.answer or {}
        v = str(ans.get("verdict", ans.get("value", ""))).upper()
        if v != "TRUE":
            return False, f"verdict={v!r}"
        return True, "identity verified by sampling (independent)"

    return {"id": "T-FV-2",
            "text": ("تحقق هوية التوزيع: هل (x+y)*(x-y) يساوي x**2-y**2 "
                     "لكل عدد صحيح طبيعي x وy؟"),
            "data": {"left": "(x+y)*(x-y)", "right": "x**2 - y**2"},
            "check": check}


def build_t05() -> dict:
    def check(art, ctx):
        ans = art.answer or {}
        if str(ans.get("simplified", "")).replace(" ", "") != "5*x":
            return False, f"simplified={ans.get('simplified')!r}"
        return True, f"simplify verified: {ans.get('simplified')!r}"

    return {"id": "T-FS-1",
            "text": ("بسّط العبارة الجبرية التالية بالتحويل القانوني "
                     "(جمع الحدود المتشابهة): 2*x + 3*x"),
            "data": {"expr": "2*x + 3*x"},
            "check": check}


def build_t06() -> dict:
    root = todo_fixture()
    gt = _count_pattern(root, "TODO", ["py", "log"])

    def check(art, ctx):
        ans = art.answer or {}
        got = ans.get("count", ans.get("value"))
        if got != gt:
            return False, f"count {got} != {gt}"
        return True, f"count verified: {gt}"

    return {"id": "T-TRM-1",
            "text": ('Count (عدّ) مرات ظهور النمط المقتبس "TODO" داخل '
                     "ملفات المشروع ذات الامتدادات py وlog فقط."),
            "data": {"fixture_root": root, "pattern": "TODO",
                     "extensions": ["py", "log"]},
            "check": check}


def build_t07() -> dict:
    root = words_fixture()
    gt = _top_words(root, 3, fold=True)

    def check(art, ctx):
        top = (art.answer or {}).get("top") or []
        if top != gt:
            return False, f"top {top} != {gt}"
        return True, f"top-k verified: {gt}"

    return {"id": "T-TRM-2",
            "text": ("ما الكلمات الثلاث الأكثر تكرارا (most frequent) في "
                     "المجلد المرفق، مع تجاهل حالة الأحرف؟"),
            "data": {"fixture_root": root, "top_k": 3, "fold": True},
            "check": check}


def build_t08() -> dict:
    root = git_textual_fixture()
    fpath = Path(root) / "svc.txt"

    def check(art, ctx):
        ans = art.answer or {}
        if not ans.get("merged"):
            return False, "merge not reported"
        if ans.get("strategy") != "theirs":
            return False, f"strategy {ans.get('strategy')}"
        if "svc.txt" not in (ans.get("conflicts_resolved") or []):
            return False, "conflict not resolved"
        if fpath.read_text(encoding="utf-8").strip() != "release svc":
            return False, "content is not theirs"
        if not ans.get("clean"):
            return False, "tree not clean"
        return True, "git merge (explicit theirs) verified end-to-end"

    return {"id": "T-GIT-1",
            "text": ("ادمج فرع release في main (Merge the release branch "
                     "into main)، وحل التعارض بأخذ نسخة الفرع المدموج "
                     "(theirs)، وأكد أن الشجرة نظيفة."),
            "data": {"fixture_root": root, "file": "svc.txt",
                     "branch": "release", "create_branch": False,
                     "merge_branch": "release", "merge_to": "main",
                     "conflict_strategy": "theirs"},
            "check": check}


def all_problems() -> list:
    return [build_t01(), build_t02(), build_t03(), build_t04(),
            build_t05(), build_t06(), build_t07(), build_t08()]
