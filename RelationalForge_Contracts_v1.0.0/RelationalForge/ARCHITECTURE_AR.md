# RelationalForge — البنية المعمارية بعد إعادة التنظيم

## الهدف

تحويل المشروع إلى بنية قابلة لتعدد الواجهات (Streamlit، Web، Desktop) مع إبقاء محرك SQL والتوليد والتحقق الحالي هو مصدر التنفيذ الوحيد. إعادة التنظيم أضافت نقاط دخول وخدمات تطبيق دون إعادة كتابة خوارزميات `core/`.

## الطبقات والاعتماديات

```text
Presentation
├── ui/                       واجهة Streamlit الحالية (متوافقة)
├── web/                      HTML + CSS + JavaScript (واجهة المتصفح)
└── presentation/api/         FastAPI + REST endpoints
              │
              ▼
Application
├── application/contracts.py
└── application/services/
    ├── workspace_service.py  إعداد المصدر واعتماد المخطط
    ├── schema_service.py     تحقق وتحليل DDL
    ├── generation_service.py توليد البيانات والتحقق
    └── export_service.py     تنسيق ملفات التصدير وتجميعها
       │              │                │
       ▼              ▼                ▼
Domain Facade     Legacy Core       Infrastructure
├── domain/       └── core/         └── infrastructure/ai/provider_gateway.py
└── re-exports        محرك SQL           └── ai/ clients & provider service
    core models       والتوليد

workspace_service → ai.analysis_models + ai.schema_compiler
```

## ملكية المسؤوليات

- **Domain / Engine:** `core/schema_models.py` و`core/` يحتفظان بنماذج قاعدة البيانات ومحرك التوليد وإدارة العلاقات والحالات الحدّية والتحقق عبر SQLite والتصدير منخفض المستوى. `domain/models.py` هو سطح استيراد ثابت للطبقة الجديدة مع الإبقاء على الاستيرادات القديمة.
- **Application:** ينسق حالات الاستخدام، ويطبق حدود التحقق، ولا يعتمد على Streamlit أو HTTP أو DOM. هذه الخدمات هي المدخل المشترك لواجهات المشروع.
- **Infrastructure:** يغلّف اتصال Groq وGemini الحالي ولا يسرّب ترويسات أو مفاتيح API إلى طبقة التطبيق.
- **Presentation:** Streamlit القديم باقٍ للتوافق؛ واجهة Web الجديدة تتصل بـ FastAPI، وTauri يضم الواجهة نفسها ويشغّل API محلياً.

## تدفق SQL التقليدي

```text
DDL / Template
  → schema_service.parse_ddl
  → approve_workspace
  → generation_service.generate_data
  → GenerationEngine (المحرك الحالي)
  → DataValidator (SQLite)
  → export_service
```

## تدفق الوصف العربي

```text
Arabic description + provider key
  → AIProviderGateway (Groq/Gemini)
  → SystemAnalysis (Pydantic)
  → human review
  → compile_analysis (المترجم الحالي)
  → existing SQL parser
  → نفس GenerationEngine وDataValidator
```

الذكاء الاصطناعي لا ينشئ السجلات النهائية؛ دوره استخراج وصف بنيوي قابل للمراجعة. عند استخدام SQL مع الوصف، يظل SQL الذي يقدمه المستخدم هو المخطط الفعلي وتُفحص توافقية القواعد المستخرجة معه.

## حدود التوافق

- لم تُحذف الوحدات القديمة أو تتغير أسماء الوحدات الأساسية حتى لا تنكسر الاختبارات أو الاستيرادات الحالية.
- `app.py` و`run_app.bat` يواصلان تشغيل واجهة Streamlit القديمة.
- `run_api.py` و`run_web.bat` يقدمان المسار الجديد عبر المتصفح.
- منفذ API الافتراضي `127.0.0.1:8765`، ولا يقبل مشغل PowerShell/CLI عنوان ربط شبكياً عاماً افتراضياً.
- مفاتيح AI المرسلة من Web تبقى داخل ذاكرة الصفحة وطلب HTTPS/HTTP المحلي الحالي فقط؛ لا تُكتب في ملفات المشروع أو سجل التطبيق أو مخرجات التصدير. لا تستخدم مفاتيح حقيقية في أوصاف الاختبار.

## حدود المرحلة

هذا تنظيم تدريجي محافظ، وليس نقلاً مادياً لكل ملف `core/` إلى مجلد `domain/`. بقيت النماذج والخوارزميات داخل `core/` لأجل توافق حقيقي مثبت بالاختبارات، وأضيفت واجهة Domain مستقرة وخدمات Application فوقها. النقل المادي اللاحق لا يبرر مخاطرة إعادة تسمية imports ما دامت لا تضيف قيمة وظيفية.

## الاعتماديات الفعلية في مرحلة الانتقال

هذا التقسيم ليس بعدُ تطبيقاً كاملاً لمبدأ Dependency Inversion. خدمات `application/` تستدعي وحدات `core/` مباشرةً لتفويض تحليل SQL والتوليد والتحقق والتصدير إلى المحرك الأصلي الذي نريد الحفاظ عليه. كما يستدعي `workspace_service.py` نماذج التحليل ومترجم القواعد من `ai/` مباشرةً، بينما تمر طلبات الشبكة إلى Groq وGemini عبر `infrastructure/ai/provider_gateway.py`. ويعيد `domain/models.py` تصدير نماذج `core/schema_models.py` بدلاً من نسخها.

هذه جسور توافق مقصودة في هذا الإصدار، وتُعد حدوداً يجب على الفريق احترامها: لا تنقل أو تعِد تسمية وحدات `core/` و`ai/` دون خطة انتقال واختبارات تغطي جميع المستهلكين. الإصلاح الحالي يثبت عقود الاتصال ولا يحاول فرض إعادة هيكلة أوسع قد تغير منطق المشروع.
