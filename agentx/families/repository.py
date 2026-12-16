"""repository — التعامل مع المستودعات: تدقيق الهيكل وترتيب المشروع.

من شجرة ملفات المستودع: تصنيف الملفات (مصدر/اختبارات/توثيق/إعدادات/CI)،
كشف الناقص (README/اختبارات/رخصة/CI)، واقتراح هيكل مرتب قابل للتطبيق.
"""
from __future__ import annotations

from agentx.core.contracts import Family, Plan, Rule, Schema

SUGGESTED_LAYOUT = [
    "README.md (الفلسفة + التشغيل)",
    "LICENSE",
    "src/ (كل وحدة بجانبها اختباراتها)",
    "tests/ (اختبارات الانحدار)",
    "docs/ (الخطط والتقارير)",
    ".github/workflows/ci.yml (تشغيل الاختبارات عند كل تغيير)",
]


def classify(paths) -> dict:
    cls = {"docs": [], "src": [], "tests": [], "config": [],
           "ci": [], "other": []}
    for p in paths:
        pl = str(p).lower()
        if "github/workflows" in pl or pl.endswith(".gitlab-ci.yml") \
                or "jenkinsfile" in pl:
            cls["ci"].append(p)
        elif pl.startswith("docs/") or pl == "readme.md" \
                or pl.startswith("license") \
                or (pl.endswith(".md") and "/" not in pl):
            cls["docs"].append(p)
        elif pl.startswith(("tests/", "test/")) or "test_" in pl \
                or pl.endswith("_test.go") or pl.endswith(".spec.js"):
            cls["tests"].append(p)
        elif (pl.startswith(("src/", "lib/", "pkg/", "app/"))
              or (pl.endswith((".py", ".js", ".ts", ".go", ".java", ".rs",
                               ".c")) and "/" in pl)):
            cls["src"].append(p)
        elif pl in ("setup.py", "package.json", "requirements.txt",
                    "makefile", "dockerfile", ".gitignore",
                    "pyproject.toml"):
            cls["config"].append(p)
        else:
            cls["other"].append(p)
    return cls


def audit(paths, cls) -> list:
    names = {str(p).lower().split("/")[-1] for p in paths}
    missing = []
    if not any(n.startswith("readme") for n in names):
        missing.append("readme")
    if not cls["tests"]:
        missing.append("tests")
    if not any(n.startswith("license") for n in names):
        missing.append("license")
    if not cls["ci"]:
        missing.append("ci")
    return missing


RECOMMENDATIONS = [
    "ضع الكود المصدري في src/ وكل وحدة بجانبها اختباراتها في tests/",
    "أضف README.md يوثق الفلسفة والتشغيل، ورخصة LICENSE تحدد الاستخدام",
    "أضف CI لتشغيل الاختبارات عند كل تغيير قبل أي دمج",
]


class RepositoryFamily(Family):
    name = "repository"
    title = "المستودعات وترتيب المشاريع"
    description = ("تدقيق هيكل المستودع من شجرة الملفات: تصنيف، كشف الناقص "
                   "(README/اختبارات/رخصة/CI)، وهيكل مرتب مقترح — بجانب "
                   "عمليات git في عائلة git المنفصلة.")
    keywords = ("repo", "repository", "layout", "structure", "audit",
                "tree", "organize", "هيكل المستودع", "المستودع",
                "رتب المستودع", "تنظيم المستودع", "بنية المشروع",
                "فحص المستودع", "شجرة الملفات")

    def shape_hint(self, data) -> bool:
        return (isinstance(data, dict)
                and isinstance(data.get("tree"), list)
                and len(data["tree"]) > 0
                and all(isinstance(x, str) for x in data["tree"]))

    # ------------------------------------------------------------- install
    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("REPO-AUDIT", "تدقيق الهيكل وترتيب المشروع",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []

        def has_tree(c):
            return self.shape_hint(c.data)

        R.append(Rule(
            "REPO-0", "repository",
            "شجرة ملفات → تصنيف قاعدي صريح لكل ملف، لا تصنيف بالظن.",
            has_tree,
            lambda c: c.add_fact(
                "repo_input", {"files": len(c.data["tree"])},
                source=f"data:{self.name}")))

        R.append(Rule(
            "REPO-1", "repository",
            "حد المستودع الأدنى: README + اختبارات؛ غيابهما يُعلَن ناقصاً "
            "ولا يُعتبر مستودعاً سليماً.",
            has_tree,
            lambda c: c.add_fact("repo_minimum", ["readme", "tests"],
                                 source=f"rule:{self.name}:REPO-1")))

        R.append(Rule(
            "REPO-2", "repository",
            "التوثيق والاختبارات تسبق التوسعة: هيكل مرتب قبل إضافة ميزات.",
            has_tree,
            lambda c: c.add_fact("order_before_expand", True,
                                 source=f"rule:{self.name}:REPO-2")))
        return R

    # -------------------------------------------------------------- schema
    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("تدقيق هيكل المستودع", "REPO-AUDIT",
                    self.name, steps=[self._step])

    # ---------------------------------------------------------------- core
    def _step(self, ctx, art) -> None:
        tree = [str(p) for p in ctx.data["tree"]]
        cls = classify(tree)
        missing = audit(tree, cls)
        art.answer = {
            "classification": cls,
            "counts": {k: len(v) for k, v in cls.items()},
            "missing": missing,
            "recommendations": RECOMMENDATIONS,
            "suggested_layout": SUGGESTED_LAYOUT,
            "method": ("تصنيف قاعدي بالمسارات والامتدادات؛ الناقص يُعلَن "
                       "لا يُفترض"),
        }
        art.ok = True
        ctx.add_fact("repo_missing", missing,
                     source=f"family:{self.name}:scan")
