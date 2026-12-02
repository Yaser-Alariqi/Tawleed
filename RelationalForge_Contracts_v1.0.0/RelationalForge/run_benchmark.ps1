$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$localPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$runner = Join-Path $PSScriptRoot 'tools\run_model_benchmark.py'
$pythonKind = $null

# Prefer the project environment when it already has Pydantic.
if (Test-Path -LiteralPath $localPython) {
    & $localPython -c "import sys, pydantic; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $pythonKind = 'local' }
}

# Otherwise prefer the currently active interpreter (for example, Conda).
if (-not $pythonKind -and (Get-Command python -ErrorAction SilentlyContinue)) {
    & python -c "import sys, pydantic; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $pythonKind = 'python' }
}

# Final fallback: Python Launcher.
if (-not $pythonKind -and (Get-Command py -ErrorAction SilentlyContinue)) {
    & py -3.11 -c "import pydantic" 2>$null
    if ($LASTEXITCODE -eq 0) { $pythonKind = 'py' }
}

if (-not $pythonKind) {
    Write-Host 'لم يتم العثور على Python 3.11+ مع Pydantic. لم يتم تثبيت أي مكتبات.' -ForegroundColor Yellow
    Write-Host 'فعّل البيئة الموجودة مسبقاً ثم أعد تشغيل هذا الملف.'
    exit 1
}

Write-Host ''
Write-Host 'مقارنة نماذج الذكاء الاصطناعي عبر Groq' -ForegroundColor Cyan
Write-Host 'سيتم إدخال المفتاح بشكل مخفي، ولن يُحفظ داخل ملفات المشروع.'
Write-Host ''

$secureKey = Read-Host 'أدخل Groq API Key' -AsSecureString
if ($secureKey.Length -eq 0) {
    Write-Host 'لم يتم إدخال مفتاح API.' -ForegroundColor Red
    exit 1
}

$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
try {
    $env:GROQ_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
}

try {
    Write-Host ''
    Write-Host 'اختر حجم الاختبار:'
    Write-Host '1) اختبار سريع: وصف متجر إلكتروني واحد على النماذج الثلاثة.'
    Write-Host '2) الاختبار الكامل: الحالات العربية السبع على النماذج الثلاثة.'
    $choice = Read-Host 'اكتب 1 أو 2'

    if ($choice -eq '1') {
        $arguments = @($runner, '--case-ids', 'ecommerce_core')
    }
    elseif ($choice -eq '2') {
        $arguments = @($runner)
    }
    else {
        Write-Host 'اختيار غير صالح.' -ForegroundColor Yellow
        exit 2
    }

    if ($pythonKind -eq 'local') { & $localPython @arguments }
    elseif ($pythonKind -eq 'py') { & py -3.11 @arguments }
    else { & python @arguments }
    exit $LASTEXITCODE
}
finally {
    Remove-Item Env:\GROQ_API_KEY -ErrorAction SilentlyContinue
    $env:GROQ_API_KEY = $null
}
