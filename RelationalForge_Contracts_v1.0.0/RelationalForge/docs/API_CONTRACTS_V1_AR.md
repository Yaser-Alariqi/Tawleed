# RelationalForge — عقود API والتكامل v1.0.0

**حالة الوثيقة:** اعتماد أولي للعقود المستخرجة من التنفيذ الفعلي بتاريخ 2 ديسمبر 2026.

**المصدر المرجعي:** `contracts/openapi-v1.json` مع نماذج `application/contracts.py` و`presentation/api/schemas.py` واختبارات التوافق. هذا الملف لا يصف واجهات مستقبلية غير منفذة. رقم `info.version` داخل OpenAPI (`2.0.0`) هو إصدار التطبيق؛ أما إصدار العقد المستقل المثبت في `contracts/VERSION` فهو `1.0.0`، ومسار التوافق الأساسي هو `/api/v1`.

## 1. قواعد عامة

- Base URL المحلي: `http://127.0.0.1:8765`.
- API prefix: `/api/v1`.
- الطلبات التي تحمل JSON تستخدم `Content-Type: application/json`.
- جميع نصوص الأخطاء منطقياً باللغة العربية حيثما كانت رسالة تطبيقية.
- نماذج الطلبات ترفض الخصائص غير المعروفة؛ لا تضف حقلاً إلى طلب من جانب العميل دون تحديث العقد والتنسيق مع Backend.
- تشغيل API الافتراضي محصور بعنوان loopback (`127.0.0.1` أو `localhost` أو `::1`). لا تعرضه مباشرة على الشبكة العامة.
- لا تعيد API مفتاح مزود الذكاء الاصطناعي في الاستجابات. مفاتيح AI مدخلات طلب فقط.
- Web يستهلك API نفسها التي يستخدمها Desktop. Desktop لا يستدعي `core/` مباشرة؛ يشغّل خدمة API المحلية.

## 2. المسارات المنشورة

| الطريقة | المسار | الطلب | الاستجابة | الغرض |
|---|---|---|---|---|
| GET | `/api/v1/health` | لا يوجد | `status`, `service`, `version` | فحص الجاهزية؛ يستخدمه Tauri قبل إظهار التطبيق |
| GET | `/api/v1/ai/providers` | لا يوجد | `providers` | أسماء المزودين والنماذج الافتراضية والمتاحة |
| POST | `/api/v1/ai/validate` | `provider`, `model`, `api_key` | `status`, `provider`, `details` | اختبار اتصال المزود بمفتاح يرسله المستخدم |
| GET | `/api/v1/templates` | لا يوجد | `templates` | قوالب SQL الجاهزة وقواعدها |
| POST | `/api/v1/workspace/prepare` | `WorkspaceInput` | `mode`, `analysis`, `metadata`, `schema`, `ddl` | تحليل الوصف العربي و/أو تحليل SQL |
| POST | `/api/v1/workspace/approve` | `analysis`, `ddl`, `generation_rules` | `ddl`, `schema`, `generation_rules`, `compilation`, `analysis` | اعتماد المخطط بعد المراجعة |
| POST | `/api/v1/generate` | `GenerationInput` | النتيجة والتحقق والمقاييس وحالة التحقق | توليد البيانات والتحقق منها |
| POST | `/api/v1/exports/bundle` | `ExportInput` | ZIP (`application/zip`) | تنزيل مخرجات التوليد والتحقق |

التوثيق التفاعلي متاح محلياً من `/api/docs`، ومرجع OpenAPI في `contracts/openapi-v1.json`.

## 3. عقود الطلب

### 3.1 `AIProviderValidationInput`

| الحقل | النوع | الافتراضي/الحد | المعنى |
|---|---|---|---|
| `provider` | `groq` أو `gemini` | `groq` | مزود AI المراد اختباره |
| `model` | نص أو `null` | `null` | النموذج؛ يستخدم المزود النموذج الافتراضي عند عدم تحديده |
| `api_key` | نص أو `null` | `null` في المخطط، لكنه مطلوب عملياً وغير فارغ عند تنفيذ المسار | مفتاح المزود |

لا يقبل هذا المسار `description` أو `ddl`؛ فهما ليسا جزءاً من اختبار الاتصال.

### 3.2 `WorkspaceInput` — تجهيز مساحة العمل

الحقول: `description` نص افتراضيه فارغ، `clarifications` نص افتراضيه فارغ، `ddl` نص افتراضيه فارغ، `provider` (`groq` أو `gemini`، الافتراضي `groq`)، `model` اختياري، `api_key` اختياري في نموذج البيانات.

قواعد التنفيذ:

- يجب إدخال `description` أو `ddl` على الأقل.
- عند إدخال `description` يلزم مفتاح API صالح ومتاح؛ لا يلزم مفتاح عند SQL فقط.
- عند تقديم الوصف وSQL معاً تكون `mode = combined`، ويُرجع `schema` المحلل من SQL، بينما يعيد `analysis` تحليل الوصف.
- قيم `mode` المسموحة: `ai`, `sql`, `combined`.
- `analysis` و`metadata` و`schema` يمكن أن تكون `null` بحسب المسار.
- `metadata` تشخيصية منقّاة، ولا تتضمن المفتاح أو ترويسات المصادقة.

### 3.3 `WorkspaceApprovalInput` — اعتماد المخطط

| الحقل | النوع | المعنى |
|---|---|---|
| `analysis` | كائن JSON أو `null` | كائن `SystemAnalysis` الذي راجعه المستخدم |
| `ddl` | نص | SQL النهائي الذي راجعه المستخدم؛ يمكن أن يكون فارغاً في مسار AI إذا أمكن إنشاء SQL من التحليل |
| `generation_rules` | كائن JSON | قواعد القالب في مسار SQL؛ عند وجود `analysis` تُستخرج القواعد من التحليل والمترجم |

تتحقق الخدمة من صحة التحليل وتوافق قواعد العمل مع المخطط، ثم تعيد SQL النهائي و`schema` والقواعد ونتيجة الترجمة.

### 3.4 `GenerationInput` — التوليد

| الحقل | النوع | الافتراضي/الحد |
|---|---|---|
| `ddl` | نص | مطلوب وغير فارغ |
| `records_per_table` | عدد صحيح | 10، من 1 إلى 100 |
| `edge_case_mode` | Boolean | `true` |
| `seed` | عدد صحيح أو `null` | 42 |
| `use_seed` | Boolean | `false`؛ إذا كان `true` يجب ألا يكون `seed` فارغاً |
| `use_business_rules` | Boolean | `true`؛ يعكس اختيار المستخدم |
| `business_rules` | كائن JSON | `{}` |
| `ai_analysis` | كائن أو `null` | بيانات تحليل للمرفقات والتقرير؛ لا يشغّل المحرك منها القواعد مباشرة |
| `ai_metadata` | كائن أو `null` | بيانات وصفية للحفظ في التصدير |
| `compilation` | كائن أو `null` | نتيجة ترجمة القواعد؛ تستخدم حالة القواعد غير المدعومة لتوصيف التحقق والتقرير |

تُمرر `business_rules` إلى المحرك لتطبيق القواعد التي يدعمها. وتُستخدم بيانات `ai_analysis` و`ai_metadata` و`compilation` للاحتفاظ بسياق المصدر والتقرير، وليست بديلاً عن كائن `business_rules` الذي يستهلكه المحرك.

**معنى حقلي تغطية قواعد العمل:**

- `business_rules_available`: هل تضمنت مواصفات المستخدم قواعد عمل، سواء كانت قابلة للتطبيق أو غير مدعومة حالياً؟
- `business_rules_enabled`: هل كان خيار تطبيق القواعد مفعّلاً من المستخدم؟ لا يعتمد على كون قاموس القواعد غير فارغ.

وجود قواعد غير مدعومة يؤدي إلى `PARTIALLY_VERIFIED` عند نجاح فحوص SQLite وعدم وجود إخفاق غير متوقع؛ ولا يجوز وصفها بأنها نُفذت.

### 3.5 `ExportInput` — التصدير

| الحقل | النوع | المعنى |
|---|---|---|
| `generation_result` | كائن JSON | نتيجة التوليد كما أعادها `/generate` |
| `validation` | كائن JSON | ملخص التحقق وتفاصيله |
| `business_rule_issues` | قائمة كائنات | مخالفات قواعد العمل؛ افتراضياً `[]` |
| `ai_analysis` | كائن أو `null` | تحليل AI المرتبط بالجلسة |
| `ai_metadata` | كائن أو `null` | معلومات النموذج والمزود المسموح بتصديرها |
| `compilation` | كائن أو `null` | القواعد المطبقة وغير المدعومة والتحذيرات |
| `business_rules_available` | Boolean | وجود قواعد في مواصفات المصدر |
| `business_rules_enabled` | Boolean | حالة خيار المستخدم |

## 4. عقود الاستجابة

### 4.1 مزودو الذكاء الاصطناعي

`providers` كائن مفاتيحه `groq` و`gemini`. كل مزود يعيد:

- `name`: الاسم المعروض.
- `default_model`: معرّف النموذج الافتراضي.
- `models`: قاموس `model_id` إلى اسم العرض.

### 4.2 القوالب

`templates` كائن مفاتيحه مثل `medical_clinic` و`ecommerce`. كل قالب يعيد `label`, `description`, `sql`, `business_rules`.

### 4.3 توليد البيانات

`/generate` يعيد:

- `generation_result`: `parsed_schema`, `config`, `insertion_order`, `blocked_tables`, `cycles`, `valid_records`, `valid_edge_records`, `invalid_records`, `edge_case_metadata`, `deferred_updates`, `warnings`.
- `validation`: `total_records_tested`, `successfully_inserted`, `failed_insertions`, عدادات قيود SQLite، `expected_failures`, `unexpected_failures`, `unexpected_successes`, `unverified_failures`, `status`, وفحوص PRAGMA و`details`.
- `business_rule_issues`, `business_rules_available`, `business_rules_enabled`.
- `ai_analysis`, `ai_metadata`, `compilation` للاحتفاظ بسياق الجلسة.
- `metrics`: أعداد الجداول والأعمدة والعلاقات والسجلات والاختبارات.
- `overall_status`: واحدة من `SUCCESS`, `PARTIALLY_VERIFIED`, `EXPECTED_FAILURE`, `UNEXPECTED_FAILURE`, `NOT_VERIFIED`.

### 4.4 حزمة التصدير

الاستجابة ملف ZIP باسم تنزيل `relationalforge-export.zip` ويحتوي بالضبط على:

1. `schema.sql`
2. `seed.sql`
3. `data.json`
4. `validation_report.json`
5. `relationalforge_csv.zip`

## 5. تمثيل البيانات عبر JSON

محرك التوليد يسمح بقيم خلوية غير نصية، لذلك لا تُرسل قيم `bytes` كأنها UTF-8.

- bytes: `{"$relationalforge_type":"bytes","hex":"..."}`.
- تاريخ/وقت: صيغة ISO-8601.
- Enum: القيمة النصية للـ Enum.
- tuple: قائمة JSON.
- القواميس التي تحتوي المفتاح المحجوز `$relationalforge_type` تُغلّف بصيغة mapping ذات `items` حتى لا يُساء تفسير بيانات المستخدم على أنها bytes.

على العميل إبقاء هذه العلامات كما هي عند إعادة إرسال `generation_result` إلى endpoint التصدير؛ يتولى `application.transport` تحويلها.

## 6. عقد الوظائف والخدمات الداخلية

هذه الوظائف مشتركة بين الواجهات وليست HTTP endpoints. التواقيع التالية من التنفيذ الحالي بعد إصلاح هذا التدقيق:

```python
parse_ddl(ddl: str) -> DatabaseSchema

prepare_workspace(
    *, description: str = "", clarifications: str = "", ddl: str = "",
    provider: str = "groq", model: str | None = None,
    api_key: str | None = None, gateway: AIProviderGateway | None = None,
) -> dict[str, Any]

approve_workspace(
    *, analysis_data: dict[str, Any] | None = None, ddl: str = "",
    generation_rules: dict[str, Any] | None = None,
) -> dict[str, Any]

generate_data(
    *, ddl: str, records_per_table: int = 10, edge_case_mode: bool = True,
    seed: int | None = 42, use_seed: bool = False,
    business_rules: dict[str, Any] | None = None,
    use_business_rules: bool = True,
    business_rules_available: bool | None = None,
) -> GenerationOutcome

build_export_files(
    *, generation_result: dict[str, Any], validation: dict[str, Any],
    business_rule_issues: list[dict[str, Any]] | None = None,
    ai_analysis: dict[str, Any] | None = None,
    ai_metadata: dict[str, Any] | None = None,
    compilation: dict[str, Any] | None = None,
    business_rules_available: bool = False,
    business_rules_enabled: bool = True,
) -> dict[str, bytes]

make_bundle(files: dict[str, bytes]) -> bytes
```

### 6.1 معنى المخرجات الداخلية

- `parse_ddl`: يعيد `DatabaseSchema`; يرفض DDL الفارغ، ويحول أخطاء التحليل إلى `DomainOperationError`، ويرفض الميزات التي أعلن المحلل أنها غير مدعومة.
- `prepare_workspace`: يعيد القاموس `mode/analysis/metadata/schema/ddl`؛ لا يعتمد على AI عند وجود SQL فقط.
- `approve_workspace`: يعيد `ddl/schema/generation_rules/compilation/analysis`. عند وجود Analysis يعيد بناء القواعد من تحليل المستخدم الذي راجعه ثم يتحقق من التوافق مع SQL. في SQL-only يحافظ على قواعد القالب المرسلة بعد فحص توافقها.
- `GenerationOutcome`: الحقول `result: GenerationResult`, `validation: ValidationSummary`, `business_rule_issues: list[dict]`, `business_rules_available: bool`, `business_rules_enabled: bool`.
- `build_export_files`: يعيد أسماء الملفات الخمسة إلى محتوى bytes؛ `make_bundle` يجمعها في ZIP.

### 6.2 نماذج المحرك والمخطط

المرجع التنفيذي للنماذج هو `core/schema_models.py`، و`domain/models.py` يعيد تصديرها كما هي:

- `DatabaseSchema`: `tables`, `source_sql`, `sqlite_ddl`, `parse_warnings`, `unsupported_features`.
- `TableSchema`: `name`, `columns`, `primary_key`, `foreign_keys`, `unique_constraints`, `check_constraints`.
- `ColumnDef`: `name`, `sql_type`, `kind`, `nullable`, `is_primary_key`, `is_autoincrement`, `unique`, `default`, `check_expressions`, `max_length`, `foreign_key`.
- `ForeignKey`: `column`, `referenced_table`, `referenced_column`, `on_delete`, `on_update`, `name`, `is_composite`.
- `GenerationConfig`: `records_per_table` (1–100), `edge_case_mode`, `seed`, `locale`, `business_rules`.
- `GenerationResult`: `parsed_schema`, `config`, `insertion_order`, `blocked_tables`, `cycles`, `valid_records`, `valid_edge_records`, `invalid_records`, `edge_case_metadata`, `deferred_updates`, `warnings`.
- `ValidationSummary`: `total_records_tested`, `successfully_inserted`, `failed_insertions`, `valid_records_tested`, `valid_edge_records_tested`, `invalid_tests_tested`, `foreign_key_violations`, `not_null_violations`, `unique_violations`, `check_violations`, `other_sql_errors`, `expected_failures`, `unexpected_failures`, `unexpected_successes`, `unverified_failures`, `status`, `pragma_foreign_key_check`, `pragma_integrity_check`, `setup_errors`, `details`.
- `ValidationDetail`: `table`, `row_index`, `record_type`, `status`, `error_type`, `message`. `record_type` أحد `valid`, `valid_edge`, `invalid_test`; و`status` أحد `SUCCESS`, `EXPECTED_FAILURE`, `UNEXPECTED_FAILURE`, `UNEXPECTED_SUCCESS`, `UNVERIFIED_FAILURE`.
- `GenerationConfig.records_per_table` حدها الأعلى 100 في المحرك أيضاً؛ ليس قيد واجهة فقط.

### 6.3 عقد تحليل الذكاء الاصطناعي

`analysis` هو كائن `SystemAnalysis` المحدد في `ai/analysis_models.py`، وليس نص SQL حرّاً. مفاتيحه العليا: `system_name`, `summary_ar`, `clarification_required`, `clarifying_questions`, `assumptions`, `tables`, `relationships`, `business_rules`, `edge_cases`.

- الجدول `TableAnalysis`: `name`, `display_name_ar`, `purpose_ar`, `is_join_table`, `source`, `columns`.
- العمود `ColumnAnalysis`: `name`, `display_name_ar`, `sql_type`, `nullable`, `primary_key`, `unique`, `foreign_key_table`, `foreign_key_column`, `description_ar`, `source`.
- العلاقة `RelationshipAnalysis`: `source_table`, `source_column`, `target_table`, `target_column`, `cardinality`, `description_ar`, `source`.
- قاعدة العمل `BusinessRuleAnalysis`: `rule_type`, `table`, `column`, `related_table`, `related_column`, `via_fk`, `limit`, `expression`, `description_ar`, `source`.
- حالة الحافة `EdgeCaseAnalysis`: `category`, `description_ar`, `expected_behavior_ar`, `is_valid`.

النماذج تفرض معرفات SQL آمنة، ونصوصاً عربية للحقول الوصفية، ومراجع داخلية صحيحة للجداول والأعمدة والعلاقات، ولا تقبل مفاتيح JSON إضافية.

### 6.4 عقد بوابة مزودي AI

`AIProviderGateway` يقدم:

- `providers() -> dict`: مزود `groq` و`gemini` مع `name/default_model/models`.
- `analyze(description, api_key, provider, model=None) -> (SystemAnalysis, metadata)`.
- `validate(api_key, provider, model=None) -> dict`.

بوابة AI تستخدم `ai.ai_service` وعميل Groq/Gemini الحاليين. أخطاء المزود المعيارية هي `AIProviderError` وتتحول في HTTP إلى 502. خطأ مزود غير معروف `ValueError` ويعود HTTP 422.

### 6.5 عقد نقل البيانات

`to_transport_data(value: Any) -> Any` و`from_transport_data(value: Any) -> Any` هما طبقة التحويل JSON الوحيدة لقيم نتائج المحرك. راجع القسم 5 لمعلمات علامة bytes وescape للقواميس المحجوزة. أي تغيير في هذه العلامات تغيير تعاقدي؛ يجب الحفاظ على round-trip عبر API والتصدير باختبار.

### 6.6 حدود الاعتماديات الفعلية

النماذج المعتمدة للمحرك لا تزال معرفة أصلياً في `core.schema_models`; ويقدم `domain.models` سطح استيراد محافظاً للتوافق. وللدقة المعمارية: خدمات Application ما زالت تستدعي بعض وحدات `core` مباشرةً بوصفها محركاً قديماً ثابتاً، كما أن `workspace_service` يستدعي `ai.analysis_models` و`ai.schema_compiler` مباشرةً، بينما تمر اتصالات المزودين الخارجية عبر `infrastructure.ai.provider_gateway`. هذا تكامل طبقي تدريجي ومحافظ، وليس فصلاً نقياً كاملاً أو Dependency Inversion مكتملاً؛ لا تُنقل هذه الاعتماديات أو يعاد تصميمها ضمن مهمة إصلاح العقود.

## 7. عقد Desktop Runtime

- عنوان الخدمة: `127.0.0.1:8765`.
- مسار الفحص: `GET /api/v1/health` ويجب أن يعيد HTTP 200 و`status=ok` و`service=RelationalForge`.
- Tauri يبدأ خدمة Python/Sidecar وينتظر Health Check قبل اعتماد تشغيل الواجهة.
- نسخة الإنتاج تعتمد على `desktop/binaries/relationalforge-api/relationalforge-api.exe` المضمّن؛ لا يُسمح بالرجوع إلى Python النظام في نسخة الإنتاج.
- إذا كان المنفذ مشغولاً، يجب أن يفشل التطبيق بوضوح وألا يتصل بخدمة أخرى موجودة على المنفذ.
- عند إغلاق Tauri يوقف عملية Backend التي بدأها هو.
- CORS المسموح حالياً: `127.0.0.1:8765`, `localhost:8765`, `tauri://localhost`, `http://tauri.localhost`, `https://tauri.localhost`.

## 8. عقد Web Frontend

يستدعي `web/app.js` هذه المسارات الثمانية المنشورة. عند بدء الصفحة يحمّل Providers وTemplates. ثم ينفذ مسارات validate/prepare/approve/generate/export بحسب اختيار المستخدم.

- يرسل JSON للطلبات الواردة ويقرأ JSON للاستجابات، باستثناء التصدير الذي يقرأ Blob عند `application/zip`.
- يعرض `overall_status` حسب القيم الخمس المحددة أعلاه.
- يعتمد في عرض بيانات التوليد على `generation_result.valid_records`, `valid_edge_records`, `invalid_records`، وحقول `validation` و`metrics`.
- أي تغيير لاسم أو شكل حقل يستهلكه `web/app.js` يتطلب تعديل العميل واختبار توافقه مع API في نفس التغيير.

## 9. عقد الأخطاء

- HTTP 422: مدخل غير صالح، SQL لا يمكن تحليله، حقل مجهول، أو شرط استخدام غير مستوفى. أخطاء FastAPI التحققية قد تعيد `detail` على شكل قائمة تفاصيل؛ أخطاء التطبيق تعيد `detail` نصياً.
- HTTP 502: أخطاء مزود AI الملتقطة كـ `AIProviderError`.
- HTTP 500: خطأ داخلي غير متوقع، مع رسالة عامة للمستخدم وتفاصيل في سجل التشغيل المحلي.
- يجب ألا تحتوي رسائل الخطأ أو metadata على مفتاح API أو Authorization header.

## 10. سياسة التغيير

الإصدار الأولي `v1.0.0` هو نقطة تثبيت للعقود الموثقة هنا. راجع `contracts/README_AR.md` قبل أي تعديل. تغييرات معنى الحقول أو حدودها أو enum الحالات لا تُجرى بصمت ضمن v1. يجب تمرير اختبارات التوافق والتكامل قبل الدمج.
