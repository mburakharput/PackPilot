param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$reportRoot = Join-Path $PSScriptRoot '.validation'
New-Item -ItemType Directory -Path $reportRoot -Force | Out-Null
$env:TEMP = $reportRoot
$env:TMP = $reportRoot
& $Python -c "import ast; from pathlib import Path; files=[*Path('.').glob('*.py'), *Path('tests').glob('*.py'), *Path('tools').glob('*.py')]; [ast.parse(p.read_text(encoding='utf-8-sig'), filename=str(p)) for p in files]"
if ($LASTEXITCODE -ne 0) { throw 'Python derleme kontrolü başarısız.' }
$testReport = Join-Path $reportRoot 'tests.xml'
& $Python tools/run_audit_tests.py -q "--basetemp=$(Join-Path $reportRoot ('run-' + [guid]::NewGuid().ToString('N')))" "--junitxml=$testReport"
$testExitCode = $LASTEXITCODE
if ($testExitCode -ne 0) { throw 'Doğrulama tamamlanamadı; .validation altındaki raporu inceleyin.' }
Write-Host 'Kaynak testleri ve arayüz oluşturma kontrolü başarılı. Gerçek kurulum/güncelleme testi çalıştırılmadı.'
