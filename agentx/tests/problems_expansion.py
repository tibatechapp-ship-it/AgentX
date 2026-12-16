"""Expanded adversarial problems for the 7 roadmap families.

W01-W07: visible (bilingual). W08-W21: hidden variants (language flipped,
data changed). Every checker recomputes ground truth here with code
written differently from the family implementation (manual scanners /
regex / set ops instead of ast / statistics.fmean) so success can't be
claimed without real verification.
"""
from __future__ import annotations

import re


# ----------------------------------------------------- independent truths
def _da_gt(columns, rows):
    gt = {}
    for j, col in enumerate(columns):
        vals = [r[j] for r in rows]
        nums = [v for v in vals
                if isinstance(v, (int, float))
                and not isinstance(v, bool)]
        if nums and len(nums) == len(vals):
            gt[str(col)] = {"count": len(vals),
                            "mean": round(sum(nums) / len(nums), 2),
                            "min": min(nums), "max": max(nums)}
        else:
            counts = {}
            for v in vals:
                counts[str(v)] = counts.get(str(v), 0) + 1
            best = sorted(counts.items(), key=lambda t: (-t[1], t[0]))[0]
            gt[str(col)] = {"count": len(vals), "unique": len(counts),
                            "top_value": best[0], "top_count": best[1]}
    return gt


def _cr_scan(code):
    """Checker-side scan: regex-based, deliberately NOT ast."""
    out = []
    lines = code.splitlines()
    for i, line in enumerate(lines, start=1):
        if re.search(r"\bprint\s*\(", line):
            out.append(("print_call", i))
        if re.search(r"def\s+\w+\s*\([^)]*=\s*(\[\s*\]|\{\s*\})", line):
            out.append(("mutable_default", i))
        if re.search(r"except\s*:", line):
            out.append(("bare_except", i))
        if re.search(r"#\s*(TODO|FIXME)", line, re.I):
            out.append(("todo_comment", i))
        if len(line) > 100:
            out.append(("long_line", i))
    order = ["print_call", "mutable_default", "bare_except", "todo_comment",
             "long_line"]
    return sorted(out, key=lambda t: (order.index(t[0]), t[1]))


def _sched_lpt(tasks, workers):
    order = sorted(tasks, key=lambda t: (-int(t["hours"]), str(t["id"])))
    loads = [0] * workers
    assignment = {i: [] for i in range(workers)}
    for t in order:
        best = 0
        for w in range(1, workers):
            if loads[w] < loads[best]:
                best = w
        assignment[best].append(str(t["id"]))
        loads[best] += int(t["hours"])
    return assignment, loads


def _log_gt(logs):
    levels = ("ERROR", "WARN", "INFO", "DEBUG")
    by_level = {lv: 0 for lv in levels}
    by_comp, errors, malformed = {}, [], []
    for i, line in enumerate(logs, start=1):
        parts = line.strip().split(" ", 2)
        if len(parts) == 3 and parts[0] in levels:
            lv, comp, msg = parts
            by_level[lv] += 1
            by_comp[comp] = by_comp.get(comp, 0) + 1
            if lv == "ERROR":
                errors.append((i, comp, msg))
        else:
            malformed.append(i)
    busiest = sorted(by_comp.items(), key=lambda t: (-t[1], t[0]))[0][0] \
        if by_comp else None
    return by_level, by_comp, errors, malformed, busiest


def _tm_gt(text):
    words, cur = [], ""
    for ch in text:
        if ch.isalnum() or ch == "_":
            cur += ch
        elif cur:
            words.append(cur)
            cur = ""
    if cur:
        words.append(cur)
    # independent sentence count: split on terminator runs
    parts = re.split(r"[.!?؟]+", text)
    sentences = len([p for p in parts if p.strip()])
    chars = sum(1 for ch in text if not ch.isspace())
    avg = round(sum(len(w) for w in words) / len(words), 2) if words else 0.0
    return (len(words), len({w.lower() for w in words}), sentences, chars,
            avg)


def _dc_gt(a, b):
    ka, kb = set(a), set(b)
    changed = [k for k in (ka & kb) if _neq(a[k], b[k])]
    return (sorted(kb - ka), sorted(ka - kb), sorted(changed))


def _neq(x, y):
    return json_norm(x) != json_norm(y)


def json_norm(v):
    import json as _json
    return _json.dumps(v, sort_keys=True, ensure_ascii=False, default=str)


def _sc_gt(fields, renames, type_map, drop):
    out, dropped, renamed, retyped = [], [], 0, 0
    for f in fields:
        name = str(f["name"])
        if name in set(drop or []):
            dropped.append(name)
            continue
        nn = str((renames or {}).get(name, name))
        nt = str((type_map or {}).get(str(f.get("type", "")),
                                      f.get("type", "")))
        renamed += nn != name
        retyped += nt != f.get("type", "")
        out.append({"name": nn, "type": nt})
    return out, dropped, renamed, retyped


# ------------------------------------------------------------- builders
def _da_problem(pid, text, columns, rows):
    gt = _da_gt(columns, rows)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("per_column") != gt:
            return False, f"per_column {ans.get('per_column')} != {gt}"
        if ans.get("rows") != len(rows) or ans.get("columns") != len(columns):
            return False, "row/column counts mismatch"
        return True, "descriptive stats verified against independent gt"

    return {"id": pid, "text": text,
            "data": {"columns": columns, "rows": rows}, "check": check}


def _cr_problem(pid, text, code):
    gt = _cr_scan(code)

    def check(art, ctx):
        ans = art.answer or {}
        got = [(f["check"], f["line"]) for f in ans.get("findings", [])]
        if got != gt:
            return False, f"findings {got} != {gt}"
        counts = ans.get("counts") or {}
        for chk, _ in gt:
            if counts.get(chk, 0) < 1:
                return False, f"count missing for {chk}"
        for f in ans.get("findings", []):
            if not (f.get("detail") or "").strip():
                return False, "finding without detail"
        if ans.get("lines") != len(code.splitlines()):
            return False, "line count mismatch"
        return True, f"static review verified: {len(gt)} findings"

    return {"id": pid, "text": text, "data": {"code": code},
            "check": check}


def _sched_problem(pid, text, workers, tasks):
    assign, loads = _sched_lpt(tasks, workers)
    makespan = max(loads)

    def check(art, ctx):
        ans = art.answer or {}
        got_assign = ans.get("assignment") or {}
        flat = [tid for ids in got_assign.values() for tid in ids]
        if sorted(flat) != sorted(str(t["id"]) for t in tasks):
            return False, f"assignment {got_assign} not a partition"
        if len(flat) != len(set(flat)):
            return False, "duplicate assignment"
        if ans.get("makespan") != makespan:
            return False, f"makespan {ans.get('makespan')} != {makespan}"
        for w, ids in got_assign.items():
            total = sum(int(t["hours"]) for t in tasks
                        if str(t["id"]) in ids)
            if (ans.get("loads") or {}).get(w) != total:
                return False, f"load mismatch for {w}"
        return True, f"LPT balancing verified: makespan={makespan}"

    return {"id": pid, "text": text,
            "data": {"workers": workers, "tasks": tasks}, "check": check}


def _log_problem(pid, text, logs):
    by_level, by_comp, errors, malformed, busiest = _log_gt(logs)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("by_level") != by_level:
            return False, f"by_level {ans.get('by_level')} != {by_level}"
        if ans.get("by_component") != by_comp:
            return False, f"by_component {ans.get('by_component')}"
        got_errors = [(e["line"], e["component"], e["message"])
                      for e in ans.get("errors", [])]
        if got_errors != errors:
            return False, f"errors {got_errors} != {errors}"
        got_malformed = [m["line"] for m in ans.get("malformed", [])]
        if got_malformed != malformed:
            return False, f"malformed {got_malformed} != {malformed}"
        if ans.get("busiest_component") != busiest:
            return False, f"busiest {ans.get('busiest_component')}"
        return True, "log analysis verified against independent parse"

    return {"id": pid, "text": text, "data": {"logs": logs},
            "check": check}


def _tm_problem(pid, text, passage):
    words, unique, sentences, chars, avg = _tm_gt(passage)

    def check(art, ctx):
        ans = art.answer or {}
        if (ans.get("words"), ans.get("unique_words"),
                ans.get("sentences"), ans.get("chars")) != \
                (words, unique, sentences, chars):
            return False, (f"metrics {(ans.get('words'), ans.get('unique_words'), ans.get('sentences'), ans.get('chars'))} "
                           f"!= {(words, unique, sentences, chars)}")
        if ans.get("avg_word_length") != avg:
            return False, f"avg {ans.get('avg_word_length')} != {avg}"
        if not ans.get("definitions"):
            return False, "definitions not documented in answer"
        return True, f"text metrics verified: {words} words, {sentences} sentences"

    return {"id": pid, "text": text, "data": {"text": passage},
            "check": check}


def _dc_problem(pid, text, a, b):
    added, removed, changed = _dc_gt(a, b)

    def check(art, ctx):
        ans = art.answer or {}
        if (ans.get("added"), ans.get("removed"),
                ans.get("changed")) != (added, removed, changed):
            return False, (f"diff {(ans.get('added'), ans.get('removed'), ans.get('changed'))} "
                           f"!= {(added, removed, changed)}")
        overlap = set(a) & set(b)
        if set(ans.get("unchanged") or []) != \
                {k for k in overlap if not _neq(a[k], b[k])}:
            return False, "unchanged set wrong"
        return True, f"document diff verified: +{added} -{removed} ~{changed}"

    return {"id": pid, "text": text,
            "data": {"doc_a": a, "doc_b": b}, "check": check}


def _sc_problem(pid, text, schema, renames=None, type_map=None, drop=None):
    out, dropped, renamed, retyped = _sc_gt(schema["fields"], renames,
                                            type_map, drop)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("fields") != out:
            return False, f"fields {ans.get('fields')} != {out}"
        if (ans.get("dropped"), ans.get("renamed_count"),
                ans.get("retyped_count")) != (dropped, renamed, retyped):
            return False, "transformation counters mismatch"
        return True, (f"schema transform verified: {len(out)} fields, "
                      f"{renamed} renamed, {len(dropped)} dropped")

    data = {"schema": schema}
    if renames:
        data["renames"] = renames
    if type_map:
        data["type_map"] = type_map
    if drop:
        data["drop"] = drop
    return {"id": pid, "text": text, "data": data, "check": check}


# --------------------------------------------------- visible (W01-W07)
def build_w01():
    return _da_problem(
        "W01",
        ("Give me the descriptive statistics for the attached table: "
         "average, min and max for each column."),
        ["employee", "salary", "department"],
        [["a", 100, "eng"], ["b", 250, "ops"], ["c", 250, "eng"],
         ["d", 80, "qa"]],
    )


def build_w02():
    return _cr_problem(
        "W02",
        ("راجع الكود المرفق واذكر مشاكل الكود قبل التنفيذ، مع رقم السطر "
         "لكل ملاحظة."),
        ("def push(item, bucket=[]):\n"
         "    print('pushing', item)\n"
         "    try:\n"
         "        bucket.append(item)\n"
         "    except:\n"
         "        pass\n"
         "    return bucket  # FIXME review\n"),
    )


def build_w03():
    return _sched_problem(
        "W03",
        ("Split the work between 3 parallel workers for the tasks below "
         "and report the makespan."),
        3,
        [{"id": "j1", "hours": 7}, {"id": "j2", "hours": 3},
         {"id": "j3", "hours": 5}, {"id": "j4", "hours": 8},
         {"id": "j5", "hours": 2}],
    )


def build_w04():
    return _log_problem(
        "W04",
        ("حلل السجلات المرفقة: عداد كل مستوى، وعدد الأخطاء، وأكثر مكوّن "
         "ظهوراً، واذكر الأسطر المخالفة للصيغة."),
        ["ERROR db connection lost", "WARN api slow response",
         "INFO api healthcheck ok", "ERROR db query timeout",
         "DEBUG auth token issued", "NOTE api something odd"],
    )


def build_w05():
    return _tm_problem(
        "W05",
        ("How many words and sentences are in the passage below? Also "
         "give the average word length."),
        ("Deterministic systems answer the same question with the same "
         "answer. Evidence gates stop invention! Do they slow us down؟ "
         "No: 19ms per solve."),
    )


def build_w06():
    return _dc_problem(
        "W06",
        ("قارن بين نسختي الإعداد في المرفق واذكر ما الذي تغير: المضاف "
         "والمحذوف والمتغير."),
        {"host": "a.example", "port": 8080, "tls": False, "retries": 3},
        {"host": "b.example", "port": 8080, "tls": True, "timeout": 30},
    )


def build_w07():
    return _sc_problem(
        "W07",
        ("Transform this schema: rename the fields per the mapping and "
         "map string to varchar."),
        {"fields": [{"name": "id", "type": "int"},
                    {"name": "fullname", "type": "str"},
                    {"name": "joined", "type": "date"}]},
        renames={"fullname": "full_name"},
        type_map={"str": "varchar"},
    )


# ---------------------------------------------- hidden variants (W08-W21)
def build_w08():
    return _da_problem(
        "W08",
        ("احسب إحصاءات الجدول المرفق: المتوسط والأدنى والأقصى لكل عمود."),
        ["city", "population", "area"],
        [["x", 1200, 40], ["y", 3400, 55], ["z", 1200, 20]],
    )


def build_w09():
    return _cr_problem(
        "W09",
        ("Review this code for issues and give line numbers; the code "
         "must not be executed."),
        ("def load(path, cache={}):\n"
         "    try:\n"
         "        return cache[path]\n"
         "    except:\n"
         "        cache[path] = print(path)\n"
         "        return cache[path]\n"
         "# TODO remove global cache\n"),
    )


def build_w10():
    return _sched_problem(
        "W10",
        ("وزع المهام المستقلة التالية على 2 عامل بموازنة الحمل واذكر "
         "مدة الإنجاز."),
        2,
        [{"id": "t1", "hours": 9}, {"id": "t2", "hours": 6},
         {"id": "t3", "hours": 4}, {"id": "t4", "hours": 1}],
    )


def build_w11():
    return _log_problem(
        "W11",
        ("Analyze the attached logs: counts per level, the verbatim error "
         "list, and the busiest component."),
        ["INFO web request served", "ERROR web 500 raised",
         "ERROR web 500 raised", "WARN db pool nearly full"],
    )


def build_w12():
    return _tm_problem(
        "W12",
        ("كم كلمة وكم جملة في الفقرة التالية؟ وما متوسط طول الكلمة؟"),
        ("هذا نص أول. وهذا نص ثانٍ! وهل ثالثٌ؟ نعم، ثلاث جمل."),
    )


def build_w13():
    return _dc_problem(
        "W13",
        ("Compare the two config documents and classify: added, removed, "
         "changed."),
        {"region": "eu", "shards": 4, "cache": "on", "mirror": False},
        {"region": "us", "shards": 4, "cache": "off", "replicas": 2},
    )


def build_w14():
    return _sc_problem(
        "W14",
        ("حوّل المخطط المرفق: أعد تسمية الحقول وفق القواعد واحذف الحقل "
         "الداخلي."),
        {"fields": [{"name": "user", "type": "str"},
                    {"name": "email", "type": "str"},
                    {"name": "ssn", "type": "str"},
                    {"name": "age", "type": "int"}]},
        renames={"user": "username"},
        drop=["ssn"],
    )


def build_w15():
    return _da_problem(
        "W15",
        ("Compute per-column statistics of the table below; mixed columns "
         "must not be silently dropped."),
        ["sku", "price", "tags"],
        [["s1", 30, "new"], ["s2", 10, "used"], ["s3", 20, "new"]],
    )


def build_w16():
    return _cr_problem(
        "W16",
        ("دقق في المقتطف البرمجي التالي واذكر ملاحظاتك قبل التنفيذ."),
        ("import os\n"
         "def scan(root, seen=[]):\n"
         "    for f in os.listdir(root):\n"
         "        print(f)\n"
         "        seen.append(f)\n"
         "    return seen\n"),
    )


def build_w17():
    return _sched_problem(
        "W17",
        ("Hand out the tasks below to 4 parallel workers, least-loaded "
         "first, and report the final makespan."),
        4,
        [{"id": "w1", "hours": 2}, {"id": "w2", "hours": 2},
         {"id": "w3", "hours": 2}, {"id": "w4", "hours": 2},
         {"id": "w5", "hours": 3}],
    )


def build_w18():
    return _log_problem(
        "W18",
        ("حلل سجل النظام: المستويات، المكوّنات، الأخطاء حرفياً، والأسطر "
         "المخالفة."),
        ["ERROR auth bad token", "bad line without level",
         "INFO auth login ok", "ERROR api null pointer",
         "WARN api latency high", "DEBUG db vacuum"],
    )


def build_w19():
    return _tm_problem(
        "W19",
        ("Count the words, sentences and unique words of the text below."),
        "AgentX never invents. It verifies. Always.",
    )


def build_w20():
    return _dc_problem(
        "W20",
        ("ما الذي تغير بين الإعدادين؟ اذكر المضاف والمحذوف والمتغير "
         "بالمفاتيح."),
        {"mode": "fast", "limit": 10, "debug": False},
        {"mode": "fast", "limit": 20, "debug": True, "extra": 1},
    )


def build_w21():
    return _sc_problem(
        "W21",
        ("Map this schema to the new field names and types; keep the "
         "field order."),
        {"fields": [{"name": "qty", "type": "int"},
                    {"name": "unit_price", "type": "float"},
                    {"name": "note", "type": "str"}]},
        renames={"unit_price": "price"},
        type_map={"float": "decimal"},
    )


def expanded_visible_problems() -> list:
    return [build_w01(), build_w02(), build_w03(), build_w04(), build_w05(),
            build_w06(), build_w07()]


def expanded_hidden_problems() -> list:
    return [build_w08(), build_w09(), build_w10(), build_w11(), build_w12(),
            build_w13(), build_w14(), build_w15(), build_w16(), build_w17(),
            build_w18(), build_w19(), build_w20(), build_w21()]
