# Contributing to AgentX — دليل المساهمة

**اللغة العربية أسفل القسم الإنجليزي — Arabic section below.**

## English

### Setup

Python ≥ 3.10, zero runtime dependencies. Everything runs from the repo root:

```bash
python3 main.py selftest                 # 139 unit tests
python3 -m agentx.tests.run_textual      # 8/8 unseen textual tasks
python3 agentx/tests/verify_security.py  # 9/9 security checks
python3 agentx/tests/verify_resilience.py # 12/12 resilience checks
bash scripts/ci.sh                       # full 14-stage CI gate
```

### The green gate (non-negotiable)

A contribution is accepted only if **all** of these stay green, with no metric regressing beyond the declared tolerance (1% on benchmarks):

- `main.py selftest` — 139/139 (or more, if you added tests)
- `run_textual` — 8/8
- `verify_security.py` — 9/9
- `verify_resilience.py` — 12/12

Security fixes must include a regression check added to the relevant suite.

### Discipline

- **Single source tree**: `main` under Git is the only source. Releases are tags; the package zip is built from `git archive` and must stay byte-identical to the tag.
- **No new runtime dependencies** without prior discussion — zero-dependency is a deliberate feature.
- **Match the surrounding code style** (comment density, naming, idiom).
- **Honest measurement**: any performance or capability claim in docs must be backed by a command anyone can run. Claimed-but-unmeasurable numbers will be removed in review.
- Commits: one logical change per commit; releases follow [SemVer-ish] tags (`vX.Y.Z`) with a CHANGELOG entry.

### Reporting security issues

Do **not** open a public issue for exploitable findings. Use a private security advisory or contact the maintainers directly; include a reproduction through the engine path.

## العربية

### التهيئة

بايثون ≥ 3.10 وبلا أي اعتماديات تشغيلية، وكل الأوامر تُشغَّل من جذر المستودع (انظر الكتلة الإنجليزية أعلاه).

### بوابة الأخضر (غير قابلة للتفاوض)

يُقبل الإرسال فقط إذا بقي كل الاختبارات خضراء: 139/139 للوحدة، و8/8 للنصية، و9/9 للأمنية، و12/12 للمرونة، وبلا انحدار معياري فوق 1%. إصلاح أي ثغرة أمنية أو مرونية يرافقه اختبار انحدار جديد في المجموعة المناسبة.

### الالتزامات

- **الشجرة المصدرية الوحيدة**: فرع `main` تحت Git هو المصدر الوحيد، والإصدارات وسوم، والحزمة تُبنى من `git archive` وتظل مطابقة بايتياً للوسم.
- **بلا اعتماديات تشغيلية جديدة** دون نقاش مسبق — الصفرية ميزة مقصودة.
- **القياس الصادق**: كل ادعاء في التوثيق يرافقه أمر قابل للتشغيل؛ الادعاء غير المقاس يُحذف في المراجعة.
- **الأمن**: الثغرات القابلة للاستغلال تُبلَّغ خفيةً ولا تُفتح كقضايا عامة.
