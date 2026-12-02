# تقرير تدقيق العقود وإصلاح الفروقات — RelationalForge

**التاريخ:** 2 ديسمبر 2026  
**الإصدار الأولي للعقود:** v1.0.0  
**نطاق التدقيق:** حزمة المصدر المطورة، المصدر الأصلي، خدمات Application، REST API، Web Frontend، وDesktop Runtime.

## 1. مصادر الفحص

تمت مقارنة الأرشيف الأصلي `RelationalForge.zip` مع الحزمة المطورة `RelationalForge_Desktop_Windows_BuildReady.zip`، ثم فحص الملفات البرمجية من النسخة المطورة. أعداد ملفات المصدر بعد استبعاد البيئة الافتراضية وملفات Python المؤقتة:

| المؤشر | العدد |
|---|---:|
| ملفات المصدر الأصلية | 71 |
| ملفات النسخة المطورة | 138 |
| ملفات المصدر الأصلية غير الموجودة في النسخة المطورة | 0 |
| ملفات أضيفت في النسخة المطورة | 67 |
| ملفات أصلية تغيرت | 13 |
| ملفات أصلية بقيت مطابقة | 58 |

تتضمن حزمة المصدر الأصلية `.venv` وملفات cache؛ لم تُستخدم تلك البيئة لتقييم الاختبارات، ولم تُضمّن في حزمة المصدر النهائية.

## 2. استخراج العقود

تم استخراج وتثبيت العقود التالية:

1. طلبات API وحقول الاستجابات الثمانية.
2. عقود خدمات Application ووظائف parsing/prepare/approve/generate/export.
3. عقود بيانات GenerationResult وValidationSummary ونماذج المخطط المعتمدة في المحرك.
4. عقد نقل bytes والتواريخ وEnums عبر JSON.
5. عقد Provider Gateway لمزودي Groq وGemini.
6. عقد اتصال Web بالـ API، بما يشمل استجابات JSON وتنزيل ZIP.
7. عقد Desktop Runtime بين Tauri وPython Sidecar، بما يشمل loopback والـ Health Check والمنفذ وإيقاف العملية.
8. عقد حالات التحقق والأخطاء.

الوثائق المرجعية: `docs/API_CONTRACTS_V1_AR.md`, `contracts/VERSION`, `contracts/openapi-v1.json`.

## 3. الفروقات المكتشفة والإصلاحات

### 3.1 معنى business_rules_available وbusiness_rules_enabled

**المشكلة:** واجهة Streamlit كانت تسجل `business_rules_enabled` من اختيار المستخدم مباشرة، بينما خدمة Application كانت تسجله على أنه `use_business_rules AND bool(business_rules)`. أدى ذلك إلى اختلاف الاستجابة بين API وStreamlit عندما لا تكون هناك قواعد، مع بقاء مفتاح التفعيل محدداً من المستخدم.

**الإصلاح:** أصبح `business_rules_enabled` يمثل اختيار المستخدم وحده. وأضيف مدخل اختياري `business_rules_available` لتمثيل وجود قواعد في المواصفات، حتى لو لم تكن القواعد مدعومة أو قابلة للتطبيق.

### 3.2 القواعد المستخرجة وغير المدعومة

**المشكلة:** API كانت تعتمد على قاموس `business_rules` فقط لحساب التوفر، ولم تشمل قواعد AI الموجودة في `ai_analysis` أو `compilation.unsupported_rules`. في المقابل كانت واجهة Streamlit تفحص القواعد المطبقة وغير المدعومة معاً.

**الإصلاح:** API تستخرج توفر القواعد من `business_rules` أو `ai_analysis.business_rules` أو `compilation.applied_rules` أو `compilation.unsupported_rules`، وتمرر القيمة لخدمة التوليد. حالات عدم التغطية تبقى `PARTIALLY_VERIFIED` ولا يُدعى أن قاعدة غير مدعومة قد نُفذت.

### 3.3 حدود طلب اختبار مزود AI

**المشكلة:** مسار `/api/v1/ai/validate` كان يستخدم `WorkspaceInput` واسعاً، رغم أنه لا يحتاج إلا إلى provider/model/api_key.

**الإصلاح:** أضيف نموذج طلب ضيق `AIProviderValidationInput` يرفض حقول مساحة العمل غير المتعلقة باختبار الاتصال.

### 3.4 Response Models غير مفعلة/غير مكتملة

**المشكلة:** كان في المشروع نموذج `GenerationResponse` جزئي لكنه غير مربوط بمسار generate، بينما معظم استجابات API كانت غير موصوفة بنماذج صريحة.

**الإصلاح:** أضيفت نماذج استجابة محددة للمسارات الثمانية وربطت بمسارات JSON. نموذج GenerationResponse أصبح يشمل حقول التغطية وAI metadata وcompilation والمقاييس وحالات التحقق الفعلية. أضيف وصف الاستجابة الثنائية ZIP في OpenAPI.

### 3.5 شرط إعادة إنتاج النتائج

**المشكلة:** يمكن لعميل API إرسال `use_seed=true` مع `seed=null`، ما يتعارض مع معنى تفعيل إعادة الإنتاج.

**الإصلاح:** أصبح هذا التركيب يرفض بـ HTTP 422، بينما يبقى `seed` اختيارياً عندما يكون `use_seed=false`.

### 3.6 تصادم علامة bytes مع بيانات المستخدم

**المشكلة:** قاموس JSON من بيانات المستخدم مطابق لشكل علامة bytes كان يمكن أن يُفسّر خطأً كبيانات ثنائية أثناء إعادة بناء نتيجة التوليد للتصدير.

**الإصلاح:** أضيف تمثيل escape للقواميس التي تتضمن المفتاح المحجوز `$relationalforge_type`، وأصبح فك bytes يتطلب الشكل الدقيق `{tag, hex}` وقيمة hex نصية صالحة.

### 3.7 رسالة مزود غير مدعوم

**المشكلة:** رسالة خطأ normalize_provider كانت مشوهة الترميز.

**الإصلاح:** صُححت الرسالة إلى نص عربي مقروء وأضيف اختبار يمنع رجوعها.

## 4. حدود الطبقات الفعلية التي يجب أن يعرفها الفريق

الفصل الحالي يحمي الواجهات من الاتصال المباشر بالمحرك، لكنه لا يزال في مرحلة انتقالية:

| المكوّن | الاعتماد الفعلي |
|---|---|
| `application.services.schema_service` | يستدعي `core.schema_parser.parse_schema` |
| `application.services.generation_service` | يستدعي `core.GenerationEngine`, `core.DataValidator`, ومدقق قواعد العمل |
| `application.services.export_service` | يستدعي وظائف التصدير القائمة في `core.exporter` |
| `application.services.workspace_service` | يعتمد على `ai.analysis_models` و`ai.schema_compiler`، ويتصل بالمزود عبر `AIProviderGateway` |
| `domain.models` | يعيد تصدير النماذج الأساسية من `core.schema_models` ولا يملك نسخاً مكررة منها |
| `presentation.api.main` | يربط خدمات Application مع نماذج النقل والـ Health/verification status والبوابة الخارجية |
| `web/app.js` | عميل HTTP؛ لا يستورد Python أو `core` مباشرة |
| `desktop/src-tauri` | يشغل خدمة API محلية ولا يستدعي محرك Python مباشرة |

هذا مقصود للحفاظ على محرك المشروع واختباراته. لذلك، أثناء توزيع مهام الفريق، يبقى `core/` مملوكاً لمطور المحرك، ويجب التنسيق مع مالكي Application/API قبل تغيير دالة أو حقل تعتمد عليه هذه الطبقات. لا يصح وصف `domain/` حالياً بأنه يحتوي كل منطق المجال أو القول إن Application معزولة تماماً عن `core/`.

## 4. الفروقات التي لم تثبت كأخطاء

- لم يظهر في مطابقة استدعاءات `web/app.js` لمسارات API أي مسار يستدعيه الويب ولا يوجد في FastAPI.
- حقول request التي يرسلها Frontend تتوافق مع نماذج الطلب المقابلة حسب الاختبارات الساكنة واختبارات TestClient.
- القيم المستخدمة في واجهة النتائج تتوافق مع استجابة `/generate` وحقول ValidationSummary وmetrics.
- حزمة التصدير تُعاد كـ `application/zip`، وتحتوي الملفات الخمسة المثبتة في الوثيقة.
- مسار Desktop يعتمد المنفذ المحلي نفسه ومسار Health Check نفسه اللذين يعلنهما API؛ فحص Windows الفعلي ليس جزءاً من هذا التدقيق.

## 5. الاختبارات

### خط الأساس قبل الإصلاح

المحاولة الأولى لجمع الاختبارات لم تبدأ بسبب غياب `sqlglot` عن بيئة الفحص. لم تكن هذه نتيجة فشل اختبار داخل منطق المشروع.

تم استخراج نسخة `sqlglot 26.33.0` من بيئة المشروع الأصلية إلى مسار اختبار محلي خارج المشروع، دون تغيير ملفات المشروع أو إضافة تلك المكتبة إلى حزمة المصدر.

**Baseline بعد تجهيز الاعتماديات المحلية:** 251 اختباراً ناجحاً.

### بعد الإصلاح

- **268 اختباراً ناجحاً.**
- **0 إخفاقات.**
- **0 اختبارات متروكة في الجولة.**
- اختبارات العقود الجديدة: 17 حالة اختبار إضافية مقارنة بخط الأساس.
- تشمل الاختبارات دورة API، بنية OpenAPI، تطابق مسارات الواجهة، قواعد العمل المتاحة وغير المدعومة، شرط seed، عدم إعادة مفتاح AI، manifest ZIP، وround-trip للـ transport.

أوامر التحقق المنفذة:

```bash
PYTHONPATH=/mnt/data/test_vendor/site-packages:$PYTHONPATH python -m pytest -q
python -m compileall -q .
node --check web/app.js
```

الأول شغّل 268 اختباراً بنجاح. يتمثل مسار `test_vendor` في مجلد بيئة الفحص فقط، وليس جزءاً من مشروع التسليم. بيئة الفحص: Python 3.13.5، Node 22.16.0، SQLGlot 26.33.0، Faker 37.12.0، FastAPI 0.128.2، Pydantic 2.13.5، Starlette 0.50.0، httpx 0.28.1، pytest 9.0.2، Uvicorn 0.48.0، NetworkX 3.6.1، NumPy 2.3.5، Pandas 2.2.3. تم توفير SQLGlot وFaker من ملفات الحزم الموجودة في `.venv` الأصلية بسبب تعذر DNS؛ وجرى اختبارهما بالإصدارات التي تتوافق مع حدود requirements.txt. لم تُنسخ أي مكتبات طرف ثالث إلى ملفات المشروع.

## 6. الفحوص غير المنفذة وحدود الادعاء

- تعذر الوصول إلى PyPI بسبب فشل DNS في بيئة الفحص؛ لذلك لا يمكن تأكيد إعادة تثبيت كل الاعتماديات من الإنترنت في هذه الجولة.
- لم يُجر اختبار اتصال حي مع Groq أو Gemini؛ الاختبارات تستخدم mocks / طبقة العزل عند الحاجة.
- لم يُبنَ MSI/NSIS في هذه الجولة، ولم يُختبر Tauri على Windows فعلي.
- لم يُنفذ اختبار متصفح حقيقي عبر Chrome/Edge باستخدام Playwright؛ اختبارات Web هنا غطت TestClient ومسارات العقود والـ JavaScript syntax، وليست اختبار قبول بصري كامل.
- Streamlit غير مثبت في بيئة التنفيذ الحالية، لذلك لم يتم تشغيل واجهة Streamlit تفاعلياً؛ تم فحص تركيب Python وتشغيل اختبارات خدمة التوليد المشتركة، لكن يلزم اختبار الواجهة نفسها في بيئة Windows المجهزة باعتماديات `requirements.txt`.
- لم يُختبر نشر عام مع DNS وHTTPS ومصادقة وخادم إنتاج.

هذه العناصر لا تُسجل كنجاح؛ تحتاج بيئة Windows واتصال إنترنت وخادم نشر عند تنفيذها.

## 7. حالة الاعتماد

**العقود:** `v1.0.0` معتمدة أولياً للاستخدام الداخلي وتوزيع مهام التطوير.  
**اختبارات العقود والتكامل المنفذة محلياً:** ناجحة 268/268.  
**اعتماد إصدار إنتاج نهائي:** غير ممنوح بعد؛ ينتظر اختبارات Windows Desktop وBrowser E2E والاتصال الحي والنشر.

## 8. الملفات التي أضيفت/حدثت في هذا العمل

- `application/contracts.py`
- `application/services/generation_service.py`
- `application/transport.py`
- `presentation/api/main.py`
- `presentation/api/schemas.py`
- `infrastructure/ai/provider_gateway.py`
- `ai/ai_service.py`
- `ui/pages/generation.py`
- `tests/test_contract_compatibility.py`
- `contracts/VERSION`
- `contracts/openapi-v1.json`
- `contracts/README_AR.md`
- `docs/API_CONTRACTS_V1_AR.md`
- `docs/CONTRACT_AUDIT_REPORT_AR.md`
- `docs/CONTRACT_RELEASE_MANIFEST_AR.md`
- `tools/export_openapi.py`
- `README.md` و`ARCHITECTURE_AR.md` (إضافة روابط وتوضيح حدود الاعتماديات الحالية)
