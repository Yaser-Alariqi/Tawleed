# بيان إصدار العقود — RelationalForge v1.0.0

- إصدار العقد: `1.0.0` في `contracts/VERSION`.
- مسارات HTTP: `/api/v1`.
- إصدار التطبيق المعلن في Health وOpenAPI: `2.0.0`.
- مواصفة OpenAPI: `contracts/openapi-v1.json`.
- دليل الحقول والتدفقات: `docs/API_CONTRACTS_V1_AR.md`.
- تقرير التدقيق والإصلاح: `docs/CONTRACT_AUDIT_REPORT_AR.md`.

## نوع التسليم

هذه الحزمة هي **حزمة المصدر الكاملة** وليست مثبت تطبيق أو نسخة تشغيل مستقلة. تتضمن كود المشروع الأصلي والتعديلات الطبقية والـ API وواجهة Web ومصدر Tauri والاختبارات والوثائق.

لا تتضمن عمداً:

- `.venv` أو أي Python environment محلي.
- `node_modules` أو مكتبات Rust build cache.
- ملفات `.exe` أو `.msi` نهائية؛ لم يتم بناء Windows installer في بيئة Linux الحالية.
- مفاتيح Groq/Gemini أو ملف `.env` حقيقي.
- نسخاً من مكتبات الطرف الثالث؛ تُثبت من `requirements.txt` و`requirements-desktop-build.txt` في بيئة البناء.

## بوابة الاختبارات

آخر فحص في بيئة التطوير: `268 passed`. راجع تقرير التدقيق لبيئة الفحص الدقيقة والحدود التي لم يمكن التحقق منها. نجاح الاختبارات الآلية لا يعادل اعتماد Windows Desktop أو اختبار مزود AI حي أو نشر Web عام.
