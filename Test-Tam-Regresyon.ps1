# PackPilot tam regresyon: proje kokunden calisir, test listesini daraltmaz.
[CmdletBinding()]
param([switch]$InstallDependencies)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
Set-Location -LiteralPath $Root
$Requirements = Join-Path $Root 'requirements-test.txt'
$Runner = Join-Path $Root 'tools\run_audit_tests.py'
if (!(Test-Path -LiteralPath $Requirements) -or !(Test-Path -LiteralPath $Runner)) {
    throw 'Bu klasor guncel PackPilot kaynak koku degil; ZIP icindeki dosyalar eksik.'
}
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $Python)) {
    & py -3 -m venv (Join-Path $Root '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Python sanal ortami olusturulamadi.' }
}
if ($InstallDependencies) {
    & $Python -m pip install -r $Requirements
    if ($LASTEXITCODE -ne 0) { throw 'Test bagimliliklari yuklenemedi; test basarili sayilmadi.' }
}
& $Python -c 'import pytest, pytestqt, PySide6, cryptography, yaml, pefile'
if ($LASTEXITCODE -ne 0) {
    throw 'Test bagimliliklari eksik. Bu betigi bir kere -InstallDependencies parametresiyle calistirin.'
}
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = $Root
$env:PYTHONUTF8 = '1'
$env:PYTHONUNBUFFERED = '1'
$ReportDir = Join-Path $Root 'test-sonuclari'
New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$Log = Join-Path $ReportDir "regresyon-$Stamp.log"
$Xml = Join-Path $ReportDir "regresyon-$Stamp.xml"
$StdErr = Join-Path $ReportDir "regresyon-$Stamp.stderr.log"
Write-Host "Tam test listesi basliyor. Kaynak: $Root"
Write-Host "Her testin adi gunluge yazilir; 5 dakika ilerleme olmazsa islem hatali olarak durdurulur."
# -vv writes the current test identifier to the log even when a Qt case hangs.
# pytest's built-in faulthandler prints Python stacks after 120 seconds of a hung test.
$Arguments = @('tools/run_audit_tests.py','-vv','-ra','--tb=short',
               '-o','faulthandler_timeout=120','"--junitxml=$Xml"')
$Process = Start-Process -FilePath $Python -ArgumentList $Arguments `
    -WorkingDirectory $Root -PassThru -NoNewWindow `
    -RedirectStandardOutput $Log -RedirectStandardError $StdErr
$IdleLimit = 300
$LastProgress = Get-Date
$LastLength = -1
$WasStalled = $false
try {
    while (-not $Process.HasExited) {
        Start-Sleep -Seconds 2
        $Process.Refresh()
        if (Test-Path -LiteralPath $Log) {
            $Length = (Get-Item -LiteralPath $Log).Length
            if ($Length -ne $LastLength) {
                $LastLength = $Length
                $LastProgress = Get-Date
            }
        }
        if (((Get-Date) - $LastProgress).TotalSeconds -ge $IdleLimit) {
            $WasStalled = $true
            Write-Host 'HATA: 300 saniye boyunca test gunlugunde ilerleme yok.'
            # Do not touch PackPilot's installed app, project data or other processes.
            # Only the exact Python process started by this script is terminated.
            Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
            break
        }
    }
    $Process.WaitForExit()
} finally {
    if (-not $Process.HasExited) {
        Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
    }
}
if ($WasStalled) {
    Add-Content -LiteralPath $StdErr -Value 'TEST_WATCHDOG=NO_PROGRESS_300_SECONDS; run incomplete, not passed'
}
$Code = if ($WasStalled) { 124 } else { $Process.ExitCode }
Write-Host "Test cikis kodu: $Code"
Write-Host "Ana gunluk: $Log"
Write-Host "Hata gunlugu: $StdErr"
Write-Host "JUnit (yalniz tamamlanirsa): $Xml"
if (Test-Path -LiteralPath $Log) { Get-Content -LiteralPath $Log -Tail 60 }
if ($Code -ne 0) { throw "Tam regresyon basarisiz veya tamamlanmadi: exit=$Code. Gunlukler korunuyor." }
Write-Host 'Tam regresyon exit=0 ile bitti. Atlanan testler raporda ayrica incelenmeli.'
