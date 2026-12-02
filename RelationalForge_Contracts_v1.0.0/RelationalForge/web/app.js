(() => {
  // Tauri 2 uses tauri://localhost on some platforms and http://tauri.localhost on Windows.
  const isTauriHost = ['tauri:', 'file:'].includes(window.location.protocol) || window.location.hostname === 'tauri.localhost';
  const API_BASE = isTauriHost ? 'http://127.0.0.1:8765' : '';
  const $ = (id) => document.getElementById(id);
  const state = {
    providers: {}, templates: {}, mode: 'sql', analysis: null, metadata: null,
    schema: null, ddl: '', generationRules: {}, compilation: null,
    aiAnalysis: null, aiMetadata: null, templateRules: {}, generation: null,
    validation: null, issues: [], overallStatus: null, metrics: null,
    businessRulesAvailable: false, businessRulesEnabled: true, page: 'source'
  };
  const labels = {source:'مصدر المخطط',review:'المراجعة',generation:'إعداد التوليد',results:'النتائج والتحقق',export:'تصدير الملفات'};

  const themeToggle = $('theme-toggle');
  const themeMeta = document.querySelector('meta[name="theme-color"]');

  function readInitialTheme() {
    let saved = null;
    try { saved = window.localStorage.getItem('relationalforge-theme'); } catch (_) {}
    if (saved === 'light' || saved === 'dark') return saved;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }

  function applyTheme(theme, persist = false) {
    const selected = theme === 'dark' ? 'dark' : 'light';
    const dark = selected === 'dark';
    document.documentElement.dataset.theme = selected;
    document.documentElement.style.colorScheme = selected;
    if (themeMeta) themeMeta.setAttribute('content', dark ? '#0b1220' : '#f4f7fb');
    themeToggle.setAttribute('aria-pressed', String(dark));
    themeToggle.setAttribute('aria-label', dark ? 'تفعيل الوضع الفاتح' : 'تفعيل الوضع الداكن');
    themeToggle.innerHTML = `<span class="theme-icon" aria-hidden="true">${dark ? '☀' : '◐'}</span><span>${dark ? 'الوضع الفاتح' : 'الوضع الداكن'}</span>`;
    if (persist) {
      try { window.localStorage.setItem('relationalforge-theme', selected); } catch (_) {}
    }
  }

  applyTheme(readInitialTheme());
  themeToggle.addEventListener('click', () => {
    applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark', true);
  });


  async function api(path, options = {}) {
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: { ...(options.body ? {'Content-Type':'application/json'} : {}), ...(options.headers || {}) }
    });
    if (!response.ok) {
      let message = `HTTP ${response.status}`;
      try { const body = await response.json(); message = body.detail || body.message || message; } catch (_) {}
      throw new Error(message);
    }
    const type = response.headers.get('content-type') || '';
    return type.includes('application/zip') ? response.blob() : response.json();
  }
  function toast(message, success = false) {
    const el = $('toast'); el.textContent = message; el.hidden = false; el.classList.toggle('ok', success);
    window.clearTimeout(toast._timer); toast._timer = window.setTimeout(() => { el.hidden = true; }, 6500);
  }
  function esc(value) { return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
  function pretty(value) { return JSON.stringify(value, null, 2); }
  function setPage(name) {
    if (['review','generation','results','export'].includes(name) && !state.schema && name !== 'review') { toast('اعتمد مخططاً صالحاً أولاً.'); return; }
    if (['results','export'].includes(name) && !state.generation) { toast('نفّذ التوليد والتحقق أولاً.'); return; }
    state.page = name;
    document.querySelectorAll('.page').forEach(node => node.classList.toggle('active', node.id === `page-${name}`));
    document.querySelectorAll('.step').forEach(node => {
      const active = node.dataset.step === name;
      node.classList.toggle('active', active);
      if (active) node.setAttribute('aria-current', 'step');
      else node.removeAttribute('aria-current');
    });
    $('page-title').textContent = labels[name]; window.scrollTo({top:0,behavior:'smooth'});
    if (name === 'generation') renderGenerationSetup();
    if (name === 'results') renderResults();
  }
  document.querySelectorAll('.step').forEach(btn => btn.addEventListener('click', () => setPage(btn.dataset.step)));
  document.querySelectorAll('[data-goto]').forEach(btn => btn.addEventListener('click', () => setPage(btn.dataset.goto)));

  async function loadMetadata() {
    try {
      const [providers, templates] = await Promise.all([api('/api/v1/ai/providers'), api('/api/v1/templates')]);
      state.providers = providers.providers; state.templates = templates.templates;
      renderModels(); renderTemplates();
      $('connection-state').textContent = 'متصل';
    } catch (error) { $('connection-state').textContent = 'تعذّر الاتصال'; toast(`تعذّر الاتصال بخدمة API: ${error.message}`); }
  }
  function renderModels() {
    const provider = $('provider').value; const config = state.providers[provider]; const select = $('model');
    if (!config) return;
    select.innerHTML = Object.entries(config.models).map(([value,label]) => `<option value="${esc(value)}">${esc(label)}</option>`).join('');
    select.value = config.default_model;
  }
  function renderTemplates() {
    const select = $('template');
    select.innerHTML = '<option value="">بدون قالب</option>' + Object.entries(state.templates).map(([key,item]) => `<option value="${esc(key)}">${esc(item.label)}</option>`).join('');
  }
  $('provider').addEventListener('change', renderModels);
  $('template').addEventListener('change', () => {
    const item = state.templates[$('template').value];
    $('template-description').textContent = item ? item.description : 'اختر قالباً لإدراج SQL جاهز قابل للتعديل.';
    if (item) { $('ddl').value = item.sql; state.templateRules = item.business_rules || {}; updateDDLSize(); }
    else { state.templateRules = {}; }
  });
  $('ddl').addEventListener('input', updateDDLSize);
  function updateDDLSize() { $('ddl-size').textContent = `${$('ddl').value.length.toLocaleString('en-US')} حرف`; }
  $('sql-file').addEventListener('change', async event => {
    const file = event.target.files[0]; if (!file) return;
    $('file-name').textContent = file.name;
    try { $('ddl').value = await file.text(); updateDDLSize(); } catch (e) { toast(`تعذرت قراءة الملف: ${e.message}`); }
  });

  $('test-ai').addEventListener('click', async () => {
    try {
      const result = await api('/api/v1/ai/validate', {method:'POST', body:JSON.stringify({provider:$('provider').value,model:$('model').value,api_key:$('api-key').value})});
      toast(`تم اختبار الاتصال مع ${result.provider} بنجاح.`, true);
    } catch (error) { toast(`فشل اختبار الاتصال: ${error.message}`); }
  });

  $('prepare-workspace').addEventListener('click', async () => {
    const description = $('description').value.trim(); const ddl = $('ddl').value.trim();
    if (!description && !ddl) { toast('أدخل وصف النظام أو SQL أو اختر قالباً جاهزاً.'); return; }
    const button = $('prepare-workspace'); button.disabled = true; button.textContent = 'جارٍ التحليل والفحص...';
    try {
      const prepared = await api('/api/v1/workspace/prepare', {method:'POST',body:JSON.stringify({
        description, clarifications:$('clarifications').value, ddl,
        provider:$('provider').value, model:$('model').value, api_key:$('api-key').value
      })});
      state.mode = prepared.mode; state.analysis = prepared.analysis; state.metadata = prepared.metadata;
      state.schema = prepared.schema; state.ddl = ddl; state.aiAnalysis = null; state.aiMetadata = null;
      state.compilation = null; state.generationRules = prepared.mode === 'sql' ? state.templateRules : {};
      state.generation = null; state.validation = null; state.issues = [];
      renderReview(prepared); setPage('review');
      toast('اكتمل تحليل المصدر. راجع المخطط واعتمده قبل التوليد.', true);
    } catch (error) { toast(`تعذّر تحليل المصدر: ${error.message}`); }
    finally { button.disabled = false; button.innerHTML = 'تحليل المصدر ومراجعته <span>←</span>'; }
  });

  function renderReview(prepared = {}) {
    $('review-source-status').textContent = state.mode === 'ai' ? 'تحليل بالذكاء الاصطناعي' : state.mode === 'combined' ? 'وصف + SQL' : 'مخطط SQL';
    $('review-ddl').value = state.ddl || (prepared.schema?.source_sql || '');
    $('analysis-summary').hidden = !state.analysis;
    if (state.analysis) {
      const a = state.analysis;
      $('analysis-summary').innerHTML = `<div class="analysis-header"><div class="analysis-symbol">✦</div><div><h3>${esc(a.system_name)}</h3><p>${esc(a.summary_ar)}</p><div class="analysis-meta"><span class="tag">${a.tables.length} جدول</span><span class="tag">${a.relationships.length} علاقة</span><span class="tag">${a.business_rules.length} قاعدة عمل</span><span class="tag">${a.edge_cases.length} حالة مقترحة</span></div></div></div>`;
      $('analysis-json').value = pretty(a); $('analysis-json-details').hidden = false;
      if (a.clarification_required) {
        $('clarification-panel').hidden = false;
        $('clarification-panel').innerHTML = `<b>يتطلب التحليل توضيحاً قبل الاعتماد</b><ul>${a.clarifying_questions.map(q=>`<li>${esc(q)}</li>`).join('')}</ul><span>أضف الإجابات في صفحة المصدر ثم أعد التحليل.</span>`;
        $('approve-workspace').disabled = true; $('approval-note').textContent = 'أجب عن الأسئلة التوضيحية وأعد التحليل.';
      } else { $('clarification-panel').hidden = true; $('approve-workspace').disabled = false; $('approval-note').textContent = 'راجع أسماء الجداول والعلاقات ثم اعتمد.'; }
      if (state.mode === 'combined' && prepared.schema) {
        const described = new Set(a.tables.map(item => item.name.toLowerCase()));
        const supplied = new Set(Object.keys(prepared.schema.tables || {}).map(name => name.toLowerCase()));
        const missing = [...described].filter(name => !supplied.has(name));
        const additional = [...supplied].filter(name => !described.has(name));
        const comparison = `<div class="analysis-meta"><span class="tag">SQL المقدم: ${supplied.size} جدول</span><span class="tag">في الوصف فقط: ${missing.length}</span><span class="tag">في SQL فقط: ${additional.length}</span></div>`;
        const mismatch = missing.length || additional.length
          ? `<div class="callout callout-warning" style="margin-top:12px">اختلاف أسماء الجداول بين الوصف وSQL — غير موجودة في SQL: ${missing.map(esc).join('، ') || 'لا يوجد'}؛ إضافية في SQL: ${additional.map(esc).join('، ') || 'لا يوجد'}. راجع المقارنة يدوياً قبل الاعتماد.</div>`
          : `<div class="callout" style="margin-top:12px;background:#eaf7f0;color:#26765a">تتطابق أسماء الجداول بين وصف النظام وSQL المقدم.</div>`;
        $('analysis-summary').innerHTML += comparison + mismatch;
        renderTablesFromSchema(prepared.schema);
        renderRelationsFromSchema(prepared.schema);
      } else {
        renderTablesFromAnalysis(a);
        renderRelations(a);
      }
    } else {
      $('analysis-json-details').hidden = true; $('clarification-panel').hidden = true;
      renderTablesFromSchema(prepared.schema || state.schema); renderRelationsFromSchema(prepared.schema || state.schema);
      $('approve-workspace').disabled = false; $('approval-note').textContent = 'المخطط جاهز للفحص والاعتماد.';
    }
  }
  function renderTablesFromAnalysis(a) {
    $('table-count').textContent = `${a.tables.length} جدول`;
    $('schema-tables').innerHTML = a.tables.map(table => `<div class="schema-table-card"><div class="schema-table-head"><b>${esc(table.display_name_ar)} <small dir="ltr">${esc(table.name)}</small></b><small>${table.columns.length} عمود</small></div>${table.columns.map(col=>`<div class="column-line"><code>${esc(col.name)}</code><span>${esc(col.display_name_ar)} · ${esc(col.sql_type)}${col.primary_key?' · PK':''}${col.unique?' · UNIQUE':''}${col.nullable?'':' · NOT NULL'}</span></div>`).join('')}</div>`).join('');
  }
  function renderTablesFromSchema(schema) {
    if (!schema?.tables) { $('schema-tables').innerHTML='<div class="empty-state">لا يوجد مخطط بعد.</div>'; $('table-count').textContent='0 جدول'; return; }
    const tables = Object.values(schema.tables); $('table-count').textContent = `${tables.length} جدول`;
    $('schema-tables').innerHTML = tables.map(table=>`<div class="schema-table-card"><div class="schema-table-head"><b dir="ltr">${esc(table.name)}</b><small>${table.columns.length} عمود</small></div>${table.columns.map(col=>`<div class="column-line"><code>${esc(col.name)}</code><span>${esc(col.sql_type)}${col.is_primary_key?' · PK':''}${col.unique?' · UNIQUE':''}${col.nullable?'':' · NOT NULL'}</span></div>`).join('')}</div>`).join('');
  }
  function renderRelations(a) {
    const cards = [];
    (a.relationships || []).forEach(rel => cards.push(`<div class="detail-card"><b>${esc(rel.source_table)}.${esc(rel.source_column)} ← ${esc(rel.target_table)}.${esc(rel.target_column)}</b><p>${esc(rel.description_ar)} · ${esc(rel.cardinality)}</p></div>`));
    (a.business_rules || []).forEach(rule => cards.push(`<div class="detail-card"><b>${esc(rule.rule_type)} · ${esc(rule.table)}.${esc(rule.column)}</b><p>${esc(rule.description_ar)}</p></div>`));
    (a.assumptions || []).forEach(item => cards.push(`<div class="detail-card"><b>افتراض</b><p>${esc(item)}</p></div>`));
    $('schema-relations').innerHTML = cards.length ? cards.join('') : '<div class="empty-state">لم تُستخرج علاقات أو قواعد عمل إضافية.</div>';
  }
  function renderRelationsFromSchema(schema) {
    const fk = [];
    Object.values(schema?.tables || {}).forEach(table => (table.foreign_keys || []).forEach(rel => fk.push(`<div class="detail-card"><b>${esc(table.name)}.${esc(rel.column)} ← ${esc(rel.referenced_table)}.${esc(rel.referenced_column)}</b><p>مفتاح خارجي</p></div>`)));
    $('schema-relations').innerHTML = fk.length ? fk.join('') : '<div class="empty-state">لا توجد مفاتيح خارجية معرّفة في المخطط.</div>';
  }
  $('approve-workspace').addEventListener('click', async () => {
    let analysis = state.analysis;
    if (analysis) {
      try { analysis = JSON.parse($('analysis-json').value); }
      catch (error) { toast(`JSON غير صالح: ${error.message}`); return; }
      if (analysis.clarification_required) { toast('أجب عن الأسئلة التوضيحية ثم أعد التحليل.'); return; }
    }
    const ddl = $('review-ddl').value.trim(); const button = $('approve-workspace'); button.disabled = true; button.textContent = 'جارٍ اعتماد المخطط...';
    try {
      const approved = await api('/api/v1/workspace/approve', {method:'POST',body:JSON.stringify({analysis,ddl,generation_rules:analysis ? {} : state.templateRules})});
      state.analysis = approved.analysis; state.schema = approved.schema; state.ddl = approved.ddl;
      state.generationRules = approved.generation_rules || state.templateRules || {};
      state.compilation = approved.compilation; state.aiAnalysis = approved.analysis;
      state.aiMetadata = state.metadata;
      state.businessRulesAvailable = Object.keys(state.generationRules).length > 0;
      renderTablesFromSchema(state.schema); renderRelationsFromSchema(state.schema);
      setPage('generation'); toast('تم اعتماد المخطط بنجاح. محرك التوليد جاهز.', true);
    } catch (error) { toast(`لم يتم اعتماد المخطط: ${error.message}`); }
    finally { button.disabled = false; button.innerHTML='اعتماد المخطط والمتابعة <span>←</span>'; }
  });

  $('records-count').addEventListener('input', () => $('records-value').textContent = $('records-count').value);
  $('use-seed').addEventListener('change', () => $('seed-value').disabled = !$('use-seed').checked);
  function renderGenerationSetup() {
    const tables = Object.values(state.schema?.tables || {});
    const counts = [
      ['الجداول',tables.length,'المخطط المعتمد'],
      ['الأعمدة',tables.reduce((n,t)=>n+t.columns.length,0),'في جميع الجداول'],
      ['العلاقات',tables.reduce((n,t)=>n+t.foreign_keys.length,0),'مفاتيح خارجية'],
      ['قواعد العمل',Object.values(state.generationRules || {}).reduce((n,v)=>n+(Array.isArray(v)?v.length:0),0),'قواعد قابلة للتطبيق']
    ];
    $('generation-schema-summary').innerHTML = counts.map(([name,value,note])=>`<div class="metric-card"><small>${name}</small><strong>${value}</strong><em>${note}</em></div>`).join('');
    const unsupported = state.compilation?.unsupported_rules || [];
    $('rule-notes').textContent = unsupported.length ? `قواعد لم تُطبق آلياً: ${unsupported.join('، ')}` : '';
  }
  $('run-generation').addEventListener('click', async () => {
    const button = $('run-generation'); button.disabled = true; button.textContent='جارٍ التوليد والتحقق...';
    try {
      const output = await api('/api/v1/generate', {method:'POST',body:JSON.stringify({
        ddl:state.ddl, records_per_table:Number($('records-count').value), edge_case_mode:$('edge-mode').checked,
        seed:Number($('seed-value').value || 42), use_seed:$('use-seed').checked,
        use_business_rules:$('use-rules').checked, business_rules:state.generationRules,
        ai_analysis:state.aiAnalysis, ai_metadata:state.aiMetadata, compilation:state.compilation
      })});
      state.generation = output.generation_result; state.validation = output.validation;
      state.issues = output.business_rule_issues || []; state.overallStatus = output.overall_status;
      state.metrics = output.metrics; state.businessRulesAvailable = output.business_rules_available;
      state.businessRulesEnabled = output.business_rules_enabled; setPage('results');
      toast('اكتمل التوليد وفحص البيانات بواسطة SQLite.', true);
    } catch (error) { toast(`فشل التوليد أو التحقق: ${error.message}`); }
    finally { button.disabled = false; button.innerHTML='توليد البيانات والتحقق <span>⚙</span>'; }
  });

  function renderResults() {
    const statusMap = {SUCCESS:'تم التحقق بنجاح',PARTIALLY_VERIFIED:'تحقق جزئي',EXPECTED_FAILURE:'مخالفات متوقعة',UNEXPECTED_FAILURE:'إخفاق غير متوقع',NOT_VERIFIED:'لم يكتمل التحقق'};
    const status = state.overallStatus || 'UNKNOWN'; $('overall-status').textContent = statusMap[status] || status;
    $('overall-status').className = `review-status ${status==='SUCCESS'?'success':''}`;
    const metrics = state.metrics || {}; const items = [
      ['السجلات الصحيحة',metrics.valid_records || 0,'بيانات طبيعية'],['حالات الحواف الصالحة',metrics.valid_edge_records || 0,'قيم صالحة غير معتادة'],
      ['اختبارات المخالفات',metrics.invalid_tests || 0,'سجلات يجب رفضها'],['السجلات المفحوصة',metrics.tested_records || 0,'داخل SQLite'],
      ['الإخفاقات المتوقعة',metrics.expected_failures || 0,'رفض مطابق للقيد'],['إخفاقات غير متوقعة',metrics.unexpected_failures || 0,'تحتاج مراجعة'],
      ['رفض غير مثبت',metrics.unverified_failures || 0,'لم يثبت سببه بدقة'],['العلاقات',metrics.relationships || 0,'في المخطط']
    ];
    $('result-metrics').innerHTML = items.map(([label,value,note])=>`<div class="metric-card"><small>${label}</small><strong>${Number(value).toLocaleString('en-US')}</strong><em>${note}</em></div>`).join('');
    const v = state.validation || {};
    $('validation-summary').innerHTML = [
      ['إدراج ناجح',v.successfully_inserted,'good'],['فشل متوقع',v.expected_failures,'good'],['فشل غير متوقع',v.unexpected_failures,'bad'],
      ['NOT NULL',v.not_null_violations,''],['UNIQUE',v.unique_violations,''],['FOREIGN KEY',v.foreign_key_violations,''],['CHECK',v.check_violations,'']
    ].map(([name,value,cls])=>`<span class="summary-chip ${cls}">${name}: ${value || 0}</span>`).join('');
    const details = v.details || []; $('detail-count').textContent = `${details.length} فحص`;
    $('validation-rows').innerHTML = details.slice(0,300).map(item=>{
      const ok = ['SUCCESS','EXPECTED_FAILURE'].includes(item.status);
      return `<tr><td dir="ltr">${esc(item.table)}</td><td>${esc(item.record_type)}</td><td><span class="status-label ${ok?'success':'failed'}">${esc(item.status)}</span></td><td>${esc(item.error_type || '—')}</td><td>${esc(item.message || '—')}</td></tr>`;
    }).join('') || '<tr><td colspan="5">لا توجد تفاصيل تحقق لعرضها.</td></tr>';
    $('valid-data-preview').textContent = pretty({valid_records:state.generation.valid_records,valid_edge_records:state.generation.valid_edge_records}).slice(0,9000);
    $('invalid-data-preview').textContent = pretty(state.generation.invalid_records).slice(0,9000);
  }

  $('download-export').addEventListener('click', async () => {
    const button = $('download-export'); button.disabled = true; button.textContent='جارٍ تجهيز الحزمة...';
    try {
      const blob = await api('/api/v1/exports/bundle', {method:'POST',body:JSON.stringify({
        generation_result:state.generation, validation:state.validation, business_rule_issues:state.issues,
        ai_analysis:state.aiAnalysis, ai_metadata:state.aiMetadata, compilation:state.compilation,
        business_rules_available:state.businessRulesAvailable, business_rules_enabled:state.businessRulesEnabled
      })});
      const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href=url; anchor.download='relationalforge-export.zip';
      document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(url); toast('تم تجهيز حزمة التصدير.', true);
    } catch (error) { toast(`تعذر تجهيز حزمة التصدير: ${error.message}`); }
    finally { button.disabled = false; button.innerHTML='تنزيل حزمة التصدير <span>↓</span>'; }
  });

  $('reset-workspace').addEventListener('click', () => {
    if (!window.confirm('بدء مساحة جديدة؟ ستُمسح نتائج الجلسة الحالية من الصفحة.')) return;
    ['description','clarifications','ddl','review-ddl','analysis-json','api-key'].forEach(id=>$(id).value='');
    $('template').value=''; $('template-description').textContent='اختر قالباً لإدراج SQL جاهز قابل للتعديل.';
    state.mode='sql'; state.analysis=null; state.metadata=null; state.schema=null; state.ddl='';
    state.generationRules={}; state.compilation=null; state.aiAnalysis=null; state.aiMetadata=null;
    state.generation=null; state.validation=null; state.issues=[]; state.metrics=null; state.templateRules={};
    updateDDLSize(); setPage('source'); toast('تم إنشاء مساحة عمل جديدة.', true);
  });

  loadMetadata();
})();
