"""integrations — الربط بالبرامج: موائمات بأوامر جاهزة للتنفيذ.

كل موائم يعرف أداته الثنائية: available() يفحص التوفر فعلياً (shutil.which)،
وبناء خطة أوامر (cmd + لماذا). التنفيذ الفعلي فقط عند توفر الأداة — وإلا
خطة جاهزة للتنفيذ اليدوي أو الآلي لاحقاً (سياسة R-INT-1).
"""
from __future__ import annotations

import shutil

from agentx.core.contracts import Family, Plan, Rule, Schema


class Adapter:
    def __init__(self, name: str, binary, actions_builder):
        self.name = name
        self.binary = binary
        self._builder = actions_builder

    def available(self) -> bool:
        if not self.binary:
            return False
        return shutil.which(self.binary) is not None

    def build_actions(self, task: str) -> list:
        return self._builder(task)


GITHUB = Adapter("github", "gh", lambda task: [
    {"cmd": "gh auth status", "why": "التحقق من الاتصال قبل أي عملية"},
    {"cmd": f"gh repo create {task} --private --source . --push",
     "why": "إنشاء المستودع ورفع الكود"},
    {"cmd": "gh pr create --fill", "why": "فتح طلب دمج للمراجعة"},
])
VERCEL = Adapter("vercel", "vercel", lambda task: [
    {"cmd": "vercel whoami", "why": "التحقق من الحساب"},
    {"cmd": "vercel --prod", "why": "نشر نسخة الإنتاج"},
])
CANVA = Adapter("canva", None, lambda task: [
    {"cmd": "canva-api: design export (PNG/PDF)",
     "why": "تصدير التصميم عبر الواجهة البرمجية — لا أداة سطرية رسمية"},
])
DOCKER = Adapter("docker", "docker", lambda task: [
    {"cmd": "docker version", "why": "التحقق من التوفر"},
    {"cmd": f"docker build -t {task} . && docker run --rm {task}",
     "why": "بناء وتشغيل حاوية المهمة"},
])
MAKE = Adapter("make", "make", lambda task: [
    {"cmd": "make test", "why": "تشغيل اختبارات المشروع"},
])

ADAPTERS = [GITHUB, VERCEL, CANVA, DOCKER, MAKE]


class IntegrationsFamily(Family):
    name = "integrations"
    title = "الربط بالبرامج"
    description = ("موائمات موحدة لأدوات خارجية (GitHub/Vercel/Canva/Docker/"
                   "Make): فحص توفر فعلي، خطة أوامر بكل خطوة ولماذا، وتنفيذ "
                   "عند التوفر فقط — وإلا خطة جاهزة بلا ادعاء نجاح.")
    keywords = ("github", "vercel", "canva", "docker", "make", "integration",
                "deploy", "publish", "اربط", "نشر على", "تكامل", "انشر")

    def shape_hint(self, data) -> bool:
        return isinstance(data, dict) \
            and isinstance(data.get("targets"), list) \
            and len(data["targets"]) > 0

    # ------------------------------------------------------------- install
    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("INT-PLAN", "خطة تكامل بأوامر جاهزة",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []

        def targets(c):
            return self._targets(c)

        R.append(Rule(
            "IN-0", "integrations",
            "الهدف البرمجي/البيانات تحدد الموائمات المطلوبة — لا تكامل "
            "بلا هدف واضح.",
            targets,
            lambda c: c.add_fact("integration_targets", self._targets(c),
                                 source=f"rule:{self.name}:IN-0")))

        R.append(Rule(
            "IN-1", "integrations",
            "التوفر يُفحص فعلياً (which)؛ ما لا يتوفر يبقى خطة ولا يُدَّعى "
            "نجاحه.",
            targets,
            lambda c: c.add_fact("availability_checked", True,
                                 source=f"rule:{self.name}:IN-1")))
        return R

    # -------------------------------------------------------------- schema
    def _targets(self, ctx) -> list:
        if isinstance(ctx.data.get("targets"), list) and ctx.data["targets"]:
            return [str(t).lower() for t in ctx.data["targets"]]
        t = ctx.text.lower()
        found = [ad.name for ad in ADAPTERS if ad.name in t]
        return found or [ad.name for ad in ADAPTERS]

    def _applicable(self, ctx) -> bool:
        return bool(ctx.facts.get("goal_integrations")) \
            or self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("خطة تكامل بأوامر جاهزة", "INT-PLAN",
                    self.name, steps=[self._step])

    # ---------------------------------------------------------------- core
    def _step(self, ctx, art) -> None:
        targets = self._targets(ctx)
        task = str(ctx.data.get("task_name") or "agentx-task")
        out = []
        for ad in ADAPTERS:
            if ad.name not in targets:
                continue
            out.append({
                "name": ad.name,
                "binary": ad.binary,
                "available": ad.available(),
                "actions": ad.build_actions(task),
            })
        art.answer = {
            "adapters": out,
            "policy": ("التنفيذ الفعلي فقط عند توفر الأداة على الجهاز؛ "
                       "وإلا خطة جاهزة للتنفيذ لاحقاً — لا ادعاء نجاح "
                       "بلا تنفيذ"),
        }
        art.ok = True
        ctx.add_fact("integrations_planned",
                     [a["name"] for a in out],
                     source=f"family:{self.name}:plan")
