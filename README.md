# AgentX — a deterministic, security-hardened general-task agent engine

**No LLM required. No API keys. No hallucination. Reproducible results.**

AgentX is a rule-based general-task agent engine: 20 registered capability families (planning, search, git, data analysis, code review, scheduling, log analysis, text metrics, ...), a fact ledger that forbids invented facts, a four-human-language goal layer (Arabic/English/French/Spanish), an optional LLM bridge, and a hybrid generate-then-verify path. Every answer carries its evidence chain; the unknown is declared `UNVERIFIED` — never fabricated.

![tests](https://img.shields.io/badge/tests-139%2F139-green) ![security](https://img.shields.io/badge/security_checks-9%2F9-green) ![resilience](https://img.shields.io/badge/resilience_checks-12%2F12-green) ![textual](https://img.shields.io/badge/new_textual_tasks-8%2F8-green) ![license](https://img.shields.io/badge/license-MIT-orange)

## Measured results (v1.2.0 — every number reproducible from this repo)

| Metric | AgentX (rules) | Baseline (no rules) |
|---|---|---|
| Adversarial eval, independent checker | **40/40 (100%)** | 6/40 (15%) |
| Average solve time | **19.6 ms/task** | — |
| Evidence chain per answer | **13.5 grounded facts** | none |
| Unseen textual tasks (independent checker) | **8/8 (100%)** | — |
| Security checks through the real engine path | **9/9** | — |
| Resilience checks (circuit breaker + HMAC + rotation + health) | **12/12** | — |

## Quick start (Python ≥ 3.10, zero runtime dependencies)

```bash
git clone https://github.com/tibatechapp-ship-it/AgentX.git
cd AgentX
python3 main.py selftest                 # 139 unit tests — OK
python3 -m agentx.tests.run_textual      # 8/8 unseen textual tasks
python3 agentx/tests/verify_security.py  # 9/9 security checks
python3 agentx/tests/verify_resilience.py # 12/12 resilience checks (CB + HMAC + rotation + health)
python3 main.py eval                     # adversarial eval → agentx/report/report.json
python3 main.py health                   # deterministic health report → agentx-health/1
python3 main.py guard                    # circuit-breaker transparency proof (20/20)
bash scripts/ci.sh                       # full 14-stage CI gate
```

## Repository map

| Path | What it is |
|---|---|
| `agentx/` | The engine: `core/` (contracts, context, shell guard, circuit breaker, HMAC channel, base agent), `families/` (20 capability families), `bridge.py` (optional LLM bridge), `observability.py` (trace) |
| `agentx/tests/` | 139 unit tests + `problems.py` (40 adversarial problems) + `textual_problems.py` (unseen-text generalization suite) + `verify_security.py` + `verify_resilience.py` |
| `agentx/report/` | Machine-readable reports (eval, trace JSONL `agentx-trace/1`) |
| `almunafis/` | The duel harness (hand-written solvers, honest methodology, repeat wrapper) |
| `pyproject.toml` | Packaging metadata (`agentx`, Python ≥ 3.10, zero deps) |

## Why deterministic?

LLM agent frameworks (OpenHands, AutoGen, CrewAI, LangGraph) are probabilistic: same input, different output, no replay. AgentX occupies the near-empty quadrant of **deterministic AND general**: same input → same answer, same evidence, same timing distribution — which makes it CI-friendly, audit-friendly, security-friendly and cost-zero. The optional LLM bridge widens coverage without ever letting a model invent a fact: the fact ledger gate stays in charge.

## Roadmap

Phase 0 (done): community files, topics, public repo, v1.0.2 → Phase 1 (30d): PyPI package, English docs site, public benchmark board → Phase 2 (60d): Show HN / Product Hunt launch, awesome-list PRs → Phase 3 (180d): Hugging Face Space, optional LLM bridge GA, monthly release cadence. KPIs are declared in `REVIEW.md` — everything measured, nothing claimed.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) — the green gate (139/139 tests, 8/8 textual, 9/9 security, 12/12 resilience, 14-stage fullcheck) must never regress. Security issues: please report privately, not as public issues.

## License

[MIT](LICENSE) — free for commercial and private use.

## Full documentation in Arabic — التوثيق العربي الكامل

---
# AgentX — وكيل قواعدي، بأربع لغات بشرية، ضد الهلوسة

نسخة مطوَّرة من فلسفة MiniGen (المحرك المقفل + سجل العائلات كنقطة توسعة وحيدة) مع **تفكير بلا هلوسة، بحث شامل مسند، تخطيط وجدولة، تقارير وإصلاح أخطاء، هندسة عكسية، تعلم عند عدم المعرفة، أربع لغات بشرية وثمان لغات برمجية، مستودعات وتكاملات، جسر نموذج لغوي اختياري، مسار هجين توليد-ثم-تحقق، أثر تشغيلي مكشوف، وDSL لتعريف العائلات بالمواصفة.**

## النتائج المقاسة بعد تنفيذ خطة التطوير (40 مسألة خصمية: 20 ظاهرة + 20 غير مألوفة إطلاقاً)

| المقياس | AgentX (بقواعد) | الخصم (بلا قواعد) |
|---|---|---|
| نسبة النجاح على المدقق المستقل | **40/40 (100%)** | 6/40 (15%) |
| متوسط زمن الحل | **19.6 مللي ثانية/مسألة** (تذبذب التشغيلات الموثقة دون 5%: 19.0–19.6) | — |
| سلسلة الأدلة مع كل إجابة | **13.5 حقيقة مسندة/حل** | لا شيء |
| فشل الخصم | — | اختراع تعريفات، ادعاء بلا تحقق، غياب خطط الإصلاح، أخطاء رسوم موجّهة |

- الاختبارات: `python3 main.py selftest` → **139 اختبار وحدة OK** (محرّك + توسعة + هجين + بنشفارك + مرونة).
- فحوص المرونة: `python3 agentx/tests/verify_resilience.py` → **12/12** (قاطع الدائرة + HMAC + التدوير + الصحة الموحدة عبر المسارات الحقيقية).
- التقييم الخصمي: `python3 main.py eval` → يكتب `agentx/report/report.json`.
- جسر التوجيه: `python3 main.py bridgeeval` → **20/20 صياغة طبيعية موجهة صحيحاً** (معجم حتمي، ≥90% معيار القبول).
- المسار الهجين: `python3 main.py hybrideval` → **15/15 مسألة إعادة صياغة (100%)** بمتوسط 2.2 مللي ثانية، معيار القبول ≥95%.
- البنشفارك الموحد: `python3 main.py bench` → **41/41 وكل عائلة لها سطر معياري** (أنظر قسم المرحلة 2).
- الأثر المكشوف: `python3 main.py trace` → `agentx/report/trace.jsonl` (صيغة `agentx-trace/1`).
- بوابة CI الكاملة: `bash scripts/ci.sh` (أو `python3 main.py fullcheck`) — 14 مرحلة في عمليات معزولة، تفشل عند أي انحدار معياري فوق 1%.

## خريطة القدرات (20 عائلة مسجلة بمدقق مستقل)

| المطلوب من المستخدم | العائلة | كيف تعمل فعلياً |
|---|---|---|
| التفكير بدون هلوسة | `core.contracts.FactLedger` + قواعد R-ANTIH | كل حقيقة تحمل مسقطها، وكل إجابة تخرج ببوابة أدلة؛ المجهول يُعلَّم `UNVERIFIED`/`unresolved` ولا يُخترع |
| البحث الشامل | `search` | أسئلة فرعية → أدلة اقتباس حرفي بمعرف المصدر → الغائب يُعلن `unknown` |
| ترتيب المشاريع والتخطيط | `planning` | DAG، أقرب بدء، المسار الحرج، المدة بالأيام؛ الدورة تُعلن CYCLE |
| التقارير وخطط إصلاح الأخطاء | `reporting` + حلقة المراجعة الذاتية | تقرير حسب الخطورة + خطة إصلاح تنتهي بـ«اختبار انحدار» لكل خطأ |
| الهندسة العكسية | `reverse_engineering` | تحليل ساكن `ast`؛ المواصفة قبل التعديل والكود المجهول لا يُنفَّذ |
| التعلم عند عدم المعرفة | `learning` + `core.memory` | درس حرفي من القاعدة + خزن واستدعاء؛ الغائب `unresolved` |
| لغات البرمجة | `multilang` | كشف بالبصمات النحوية (8 لغات) لا بالامتداد |
| اللغات البشرية (عربي/إنجليزي/فرنسي/إسباني) | طبقة الأهداف في `core.context` | **جدول أهداف رباعي اللغة** + إزالة التشكيل → نفس الهدف بأي لغة يعطي نفس مسار الحل |
| المستودعات وgit | `git` + `repository` | دمج فعلي بتعارض theirs-ours + تدقيق هيكل وكشف الناقص |
| الربط بالبرامج | `integrations` | موائمات (GitHub/Vercel/Canva/Docker/Make): فحص توفر فعلي، خطة أوامر بـ«لماذا» |
| **تحليل البيانات الجدولية** ★ | `data_analysis` | إحصاءات وصفية لكل عمود (عدد/متوسط/أدنى/أقصى بتقريب معلن، والفئوي: فريد/الأكثر شيوعاً) — حتمي بلا إسقاط صامت |
| **مراجعة الكود الساكنة** ★ | `code_review` | قائمة فحوصات قابلة للتنفيذ (print، وسائط قابلة للتحول، except عارٍ، TODO/FIXME، أسطر طويلة) مع رقم السطر — الكود لا يُنفَّذ |
| **توزيع الأحمال** ★ | `scheduling` | LPT حتمي (الأثقل أولاً، أخف عامل) مع السندات والأحمال ومدة الإنجاز |
| **تحليل السجلات** ★ | `log_analysis` | عدادات المستوى/المكوّن + قائمة أخطاء حرفية + الأسطر المخالفة تُعلن |
| **المقاييس النصية** ★ | `text_metrics` | كلمات/جمل/أحرف/متوسط الطول بتعريفات مثبتة مكتوبة في الإجابة |
| **مقارنة الوثائق** ★ | `doc_compare` | added/removed/changed بعد توحيد تمثيل JSON، مرتبة بالمفتاح |
| **تحويل المخططات** ★ | `schema_copy` | قواعد معلنة (حذف ثم تسمية ثم نوع) مع حفظ الترتيب؛ الحقل بلا قاعدة يبقى كما هو |
| الأسس | `graph`/`threads`/`formula`/`terminal` | BFS/Dijkstra/Bellman-Ford/طوبولوجي/دورات، خيوط بقفل، تحقق صيغ ≥120 عينة، أعداد وتكرارات ملفات |

★ = عائلات أُضيفت تنفيذاً للمرحلة 2 من خطة التطوير (كل واحدة بمدقق مستقل مكتوب بأسلوب مختلف عن كود الحل).

## طبقات 2026 الجديدة (تنفيذ المراحل 1 و3 و4 من الخطة)

| الطبقة | الملف | العقد الصارم |
|---|---|---|
| جسر النموذج اللغوي الاختياري | `agentx/bridge.py` | المزود يقترح العائلة والعبارة فقط؛ كل مرشح يُحل داخل **سجل معزول** يحتوي العائلة المقترحة وحدها؛ الترشيح الخاطئ = فشل نظيف؛ مزود استدلالي حتمي (معجم مرادفات رباعي اللغة مطبَّع ضد التشكيل) + مزود `z-ai` LLM اختياري معزول يفشل بنظافة |
| المسار الهجين (توليد ثم تحقق) | `agentx/hybrid.py` | مرشحات مرتبة → حل معزول لكل مرشح → المدقق المستقل يقبل الصحيح؛ كل مرشح مرفوض مسجل بسبب رفضه؛ الأدلة محفوظة عبر الجسر |
| الأثر التشغيلي المكشوف | `agentx/observability.py` | صيغة `agentx-trace/1` (JSONL): ترتيب العائلات بدرجاته (يُعاد حسابه مستقلاً خارج المحرك)، ترشيح الجسر، المحاولات، الأدلة، الزمن |
| DSL تعريف العائلات بالمواصفة | `agentx/dsl.py` | `agentx-family-spec/1`: كلمات مفتاحية + مفتاح إدخال + سلسلة عمليات حتمية مقفلة (lines/nonempty/unique/lower/upper/count/sum/sort)؛ المواصفة الخاطئة ترفض صراحة؛ التسجيل وقت التشغيل والنواة مقفلة |

## المرحلة 2 — البنشفارك المعياري متعدد البيئات وبوابة الانحدار 1%

البنشفارك الداخلي الموحد يشغل كل عائلة على **بيئاتها الأربع** (ملفات، مستودع git، جداول بيانات، سجلات تشغيل) بمخطط نتيجة واحد `agentx-report/1`:

| البيئة | المسائل | النتيجة |
|---|---|---|
| `files` (ملفات ونصوص وكود) | 15 | 15/15 |
| `git_repo` (مستودعات ودمج وبصمة وكيل) | 3 | 3/3 |
| `data_tables` (جداول ومخططات وتخطيط) | 17 | 17/17 |
| `ops_logs` (سجلات تشغيل وتقارير) | 5 | 5/5 |
| **الإجمالي (41 حالة + سلسلة مركبة)** | **41** | **41/41 — و20/20 عائلة لها سطر معياري** |

**بوابة الانحدار الآلية** (`freeze` ثم `regression`): تُجمَّد لقطة مرجعية سطراً بسطر لكل عائلة، وكل تشغيل لاحق يقارن بها؛ أي تراجع يتجاوز **1%** (معلن في `TOLERANCE_POINTS`) يحجب الدمج برمز خروج 1 — حتى لو اجتازت اختبارات الوحدات. قواعد الحجب: انخفاض معدل عائلة، فقدان سطر معياري، عائلة بلا سطر، أو انخفاض الإجمالي. البنشفارك يُشغَّل في عملية نظيفة لكل مقارنة (العتاد الثابت كمستودع git محلي للعملية).

**بصمة الوكيل العلنية** (`card` → `agentx/report/agent_card.json`، مخطط `agent-card/1`): القدرات والسطور المعيارية والسلوك (سياسة المجهول، بوابة الأدلة، هاش الحتمية) والحدود — مولدة آلياً من التقارير الخام بلا يدوي.

## التكامل مع تطبيق رسان (عبر إضافة GitHub)

المستودع جاهز للربط بأي منصة تستهلك مستودعات GitHub. نقاط الالتزام المعرَّفة للمنصة:

- **`agentx/report/agent_card.json`** — البصمة الآلية: القدرات، السطور المعيارية، السلوك، الحدود (مخطط `agent-card/1`).
- **`agentx/report/capabilities.json`** — سجل العائلات المولد من الكود آلياً (لا يدوي)؛ أي عائلة بلا سجل تُسقطها بوابة `gates`.
- **`agentx/main.py`** — نقاط الدخول: `demo` (عرض سريع)، `bench`/`regression` (القياس والحماية)، `health`/`guard` (الصحة والقاطع)، `fullcheck` (بوابة الدمج الكاملة 14 مرحلة)، `selftest` (139 اختباراً).
- **مخطط التقارير `agentx-report/1`** — كل تقرير بغلاف موحد (إصدار + هاش SHA-256) قابل للتحقق آلياً.
- **الحتمية** — تشغيلان نظيفان يعطيان نفس هاش النتائج (`determinism_report.json`)؛ النتائج قابلة لإعادة الإنتاج على أي جهاز بلا مفاتيح خارجية.

## البنية (نواة مقفلة + نقطة توسعة واحدة + طبقات خارجية)

```
./
├── main.py                  # demo|families|rules|eval|selftest|intent|gates|
│                            # freeform|bench|freeze|regression|card|
│                            # integrations|bridgeeval|hybrideval|trace|fullcheck|
│                            # health|guard
├── scripts/ci.sh            # بوابة CI (fullcheck في عمليات معزولة)
├── agentx/
│   ├── core/                # المحرك المقفل + العقود + السياق + قاطع الدائرة + HMAC + BaseAgent
│   ├── bridge.py            # ★ جسر النموذج الاختياري (يقترح لا يقرر)
│   ├── hybrid.py            # ★ نمط المرحلتين: توليد ثم تحقق
│   ├── benchmark.py         # ★ البنشفارك الموحد متعدد البيئات
│   ├── regression.py        # ★ بوابة الانحدار 1% + تجميد اللقطة
│   ├── agent_card.py        # ★ بصمة الوكيل العلنية agent-card/1
│   ├── observability.py     # ★ أثر agentx-trace/1
│   ├── dsl.py               # ★ عائلات بالمواصفة
│   ├── rules/base_rules.py  # قواعد الأساس (رباعية اللغة)
│   ├── families/            # ★ نقطة التوسعة الوحيدة — 20 عائلة
│   ├── tests/               # 40 مسألة تقييم + 15 هجينة + 20 صياغة جسر
│   │                        # + 15 حرّة + 139 اختبار وحدة
│   └── report/              # التقارير الخام (benchmark/reference/regression/
│                            # agent_card/capabilities/determinism/trace…)
└── REVIEW.md                # مراجعة ذاتية شاملة
```

## كيف يعمل الحل

1. **جسر اختياري**: نص حر → المزود يرشح عائلة داخل سجل معزول (بلا ترشيح = فشل نظيف).
2. **ترتيب العائلات**: مطابقة كلمات ثنائية… رباعية اللغة + بصمة البيانات.
3. **سلسلة قواعد أمامية** → **مخطط وتنفيذ فعلي** → **مدقق مستقل** (يُعاد حساب الحقيقة هنا بأسلوب مختلف).
4. **حلقة مراجعة ذاتية**: تشخيص مصنَّف + درس في الذاكرة + مخطط بديل (حتى 3 جولات).
5. **بوابة الأدلة** → **ذاكرة ومقاييس** → **سجل أثر مكشوف**.

## أمثلة سريعة

```bash
python3 main.py demo          # مهام عربية وإنجليزية بمقاييس وذاكرة
python3 main.py selftest      # 139 اختبار وحدة
python3 main.py eval          # المحرك مقابل الخصم على 40 مسألة
python3 main.py bridgeeval    # دقة توجيه 20 صياغة طبيعية
python3 main.py hybrideval    # 15 مسألة هجينة توليد-ثم-تحقق
python3 main.py bench         # البنشفارك الموحد (41 حالة، 4 بيئات)
python3 main.py freeze        # تجميد اللقطة المرجعية (عند تغيير مقصود للمعيار)
python3 main.py regression    # بوابة الانحدار 1% (تحجب الدمج عند التراجع)
python3 main.py card          # بصمة الوكيل العلنية agent-card/1
python3 main.py trace         # أثر agentx-trace/1 لكل حل
python3 main.py health        # تقرير الصحة الحتمي agentx-health/1
python3 main.py guard         # إثبات شفافية قاطع الدائرة (20/20)
python3 main.py fullcheck     # بوابة القبول الكاملة (14 مرحلة)
bash scripts/ci.sh            # نفس البوابة كسكربت CI
```

## طبقات المرونة v1.1.0 (تنفيذ توصيات التقييم الهندسي الخارجي)

| الطبقة | الملف | العقد الصارم |
|---|---|---|
| قاطع الدائرة الحتمي | `core/resilience.py` | عزل عائلة بعد 3 فشل تنفيذ متتالٍ، تهدئة عدّية (tick لكل solve — بلا ساعة حائط)، ثم محاولة واحدة في `half_open`؛ نجاحها يغلق وفشلها يعيد الفتح. `GuardedRegistry` يغلف أي سجل بلمس صفر للمحرك المقفل؛ `guard` يثبت الشفافية 20/20 |
| سلامة الرسائل HMAC | `core/secure_channel.py` | مغلّف `agentx-secure-msg/1`: HMAC-SHA256 على تمثيل تعاقدي مرتب، مقارنة زمن ثابت، رفض الإعادة والقفز التسلسلي، مفتاح من البيئة فقط (≥32 بايت، لا يُطبع أبداً). السلامة لا السرية |
| الوكيل الموحد والصحة | `core/base_agent.py` | `BaseAgent` يغلف أي عائلة بواجهة واحدة (قدرات/صحة)، وتقرير `agentx-health/1` حتمي مرتب قابل للهاش — مدخل وكلاء المنظومة القادمين |

- التحقق عبر المسارات الحقيقية: `python3 agentx/tests/verify_resilience.py` → **12/12**.
- خارطة التكاملات الخارجية والتنسيق متعدد الوكلاء (ما نُفّذ وما موثق كجسور اختيارية): [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md).

## جولة المراجعة والتقوية v1.2.0 (ديسمبر 2026)

مراجعة داخلية شاملة (النواة + طبقات المرونة + أمن التنفيذ + التوثيق + التغطية)
أنتجت 6 تصحيحات حقيقية وتطويرين — كل إصلاح باختبار جديد عبر المسارات الفعلية
(التفصيل بأدلة file:line في `REVIEW.md`):

- **مصدر إصدار واحد (C1)**: النسخة كانت ثلاث قيم متضاربة (`__init__` = 1.0.0،
  المحرك المقفل = 1.0.0، `base_agent` = 1.1.0) وبطاقة الوكيل العلنية كانت
  تنشر نسخة المحرك. الآن `agentx.__version__` هو المصدر الوحيد ويطابق
  `pyproject.toml` (اختبار اتساق آلي)، ونسخة المحرك المقفل 1.0.0 موثقة
  كعقد منفصل لا يتبع الحزمة.
- **الصحة ثلاث مستويات (C2)**: حالة `down` كانت معرفة بلا مسار ينتجها؛
  الآن العائلة الفاشلة البنية بالكامل = `down`، والتقرير الإجمالي يتبع
  أسوأ حالة وكلاء.
- **عزل الدائرة عند حدود التنفيذ (C3)**: الترشيح يُحسب مرة ببداية solve؛
  عائلة تفتح دائرتها منتصف الـsolve لم تكن محجوبة عن مخطط لاحق لها. الآن
  `plans()` على دائرة مفتوحة تعيد `[]` — دفاع عمقي بلمس صفر للمحرك المقفل.
- **حدود التنفيذ تشمل cwd=None (C4)**: `run_shell` كان يفحص `allowed_roots`
  عند cwd صريح فقط؛ الآن المجلد الموروث من العملية يخضع للحدود نفسها.
- **لا ابتلاع صامت (C5)**: فشل `applicable` للمخطط يُسجل في الأثر، وفشل
  تقرير الحتمية في بطاقة الوكيل يُعلن في حقل `determinism_error`.
- **تدوير مفتاح القناة (D1)**: `SecureChannel.rotate()` و`SecureInbox.rotate()`
  يكملان التسلسل ويحملان آخر تسلسل مستلم — رسائل المفتاح القديم تُرفض
  `mac_mismatch` تلقائياً، وقاعدة تصريف العالق موثقة. مخطط الغلاف
  `agentx-secure-msg/1` بلا أي تغيير.
- **بوابة الانحدار أعيد فكّ قفلها (C7)**: اختبار selftest كان يعيد تجميد
  المرجع المعياري الحقيقي قبل مرحلة regression في كل fullcheck — فالبوابة
  المقصودة لالتقاط انحدار أي التزام كانت تقارن بلقطة عمرها ثوانٍ ولا
  تستطيع أداء وظيفتها. الآن التجميد بمسار قابل للحقن والاختبار يعمل على
  ملف مؤقت، والمرجع المجمد لم يعد يلمَس (صفر فرق بعد selftest)، والبوابة
  تقيس فعلاً ضد baseline v1.1.0: GREEN 41/41.
- **تغطية جديدة (D2)**: `test_metrics.py` و`test_main.py` (سطح CLI) +
  اختبارات التدوير والعزل والاتساق → **139 اختبار وحدة** (كانت 121)،
  **12/12** مرونة (كانت 10) و**9/9** أمنية (كانت 8).

## حدود موثقة (بلا ادعاءات)

- الذاكرة داخل العملية فقط؛ التقييمات تعمل في عمليات منفصلة (fullcheck يعزلها عمداً لأن مستودع git المؤقت محلي للعملية).
- موائمات التكامل تبني خطط أوامر وتفحص التوفر؛ التنفيذ الفعلي عند توفر الأداة.
- DSL يغطي العائلات التحويلية بعمليات مقفلة فقط؛ العائلات المعقدة تبقى ملفات بايثون.
- مزود LLM في الجسر اختياري ومعزول؛ التقييمات المقاسة تستخدم المزود الاستدلالي الحتمي كي تبقى النتائج قابلة لإعادة الإنتاج.
- كشف لغة الكود يغطي اللغات الثماني المدعومة؛ كشف لغة المهمة رباعي (عربي/إنجليزي/فرنسي/إسباني) ببصمات الكلمات الوظيفية والعلامات.
- قاطع الدائرة عزل تشغيلي لا يميّز سبب الفشل: عدّاد متتالٍ لمخرجات المخطط الفاشلة فقط؛ الفشل المعنوي (عدم تطابق المدقق) ليس فشلاً تشغيلياً ولا يعاقب، والدمج `GuardedRegistry` اختياري غير مفعل افتراضياً.
- HMAC في `secure_channel` سلامة لا سرية: لا تشفير ولا تبادل مفاتيح؛ المفتاح من بيئة المشغل ومسؤولية حفظه عليه، والقناة لا تسجل أي بيانات ولا تطبع المفتاح.
- الصحة فحص بنية حتمي داخل العملية (قواعد/مخططات/كلمات مفتاحية/عنوان) — لا مراقبة شبكة ولا عدادات حية.

## قياس التعميم النصي (أُضيف بعد مراجعة خارجية v1.0.1)

المسائل الأربعون أعلاه كتبها مؤلف المحرك — وهذا حدث يُعلن لا يُخفى.
المقياس الجديد: 8 مسائل نصية **جديدة القيم كلياً**
(`agentx/tests/textual_problems.py`) بنص يصف المهمة ومدخلات خام فقط —
لا «نوع بنية» ولا استنتاجات مكتوبة يدوياً — ومدقق مستقل يحسب الحقيقة
الأرضية بشيفرة لا تشترك مع شيفرة العائلات:

- التشغيل: `python3 -m agentx.tests.run_textual` → **8/8 (100%)** في 0.1s
  (رسمان بيانيان، تحقق هويتين، تبسيط، عدّ أنماط، أعلى تكرار، دمج git
  بتعارض).
- قيد معلن: مفردات كشف الهدف في القواعد إنجليزية (count / most frequent
  / shortest path / breadth-first search) — النصوص ثنائية اللغة عمداً؛
  هذا عقد المحرك المعلن، لا دليل تعميم عربي حر.

**توثيق صادق لمبارزة almunafis**: طرفاها حلّان مكتوبان يدوياً
(`my_solutions` مقابل `challenger`) ومحرك agentx ليس طرفاً فيها؛
جولتاها الزمنية تقيسان زمن التأليف/التنفيذ لا التعميم. تذبذب الدرجة
بين التشغيلات كان أثر ملف المزع الزمني القديم؛ الغلاف الجديد يجدد
المزع ويكرر: `bash almunafis/run_duel_repeat.sh 3` → تصويت 2:1:1
مستقر في كل جولة، زمن تأليف مقاس 0.30s ± 0.00.
