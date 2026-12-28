# PackPilot tam regresyon: proje kokunden calisir, test listesini daraltmaz.
[CmdletBinding()]
param(
    [switch]$Full, [switch]$Quick, [switch]$Standard, [switch]$Unit,
    [switch]$Integration, [switch]$UI, [switch]$Security, [switch]$Packaging,
    [switch]$Windows, [switch]$Sandbox, [switch]$Resume, [switch]$FailedOnly,
    [switch]$InstallDependencies, [Alias('Python')][string]$PythonPath = '',
    [string]$WorkspaceParent = (Join-Path $env:USERPROFILE "AppData\Local\Temp"), [string]$ReportDirectory = '',
    [ValidateSet('Module','QtCombined','Navigation','Modular','Targeted','Baseline')]
    [string]$Mode
)
$Selections = @('Full','Quick','Standard','Unit','Integration','UI','Security','Packaging','Windows','Sandbox')
$Selected = @($Selections | Where-Object { Get-Variable -Name $_ -ValueOnly })
if (($Selected.Count + [int]$Resume.IsPresent + [int]$FailedOnly.IsPresent + [int][bool]$Mode) -gt 1) {
    throw 'Tek test profili secin.'
}
$Suite = if ($Selected.Count) { $Selected[0] } else { 'Full' }
function Invoke-Regression {
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
Set-Location -LiteralPath $Root
$Requirements = Join-Path $Root 'requirements.txt'
$Runner = Join-Path $Root 'tools\run_audit_tests.py'
if (!(Test-Path -LiteralPath $Requirements) -or !(Test-Path -LiteralPath $Runner)) {
    throw 'Bu klasor guncel PackPilot kaynak koku degil; ZIP icindeki dosyalar eksik.'
}
# Command-line -PythonPath is explicit and must be honored, including errors.
# PACKPILOT_TEST_PYTHON can be inherited from an older test checkout; ignore
# it when the file no longer exists and create this checkout's own venv.
$LocalPython = Join-Path $Root '.venv\Scripts\python.exe'
$Python = ''
if ($PythonPath) {
    if (!(Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        throw "Secilen Python bulunamadi: $PythonPath"
    }
    $Python = (Resolve-Path -LiteralPath $PythonPath).Path
} elseif (Test-Path -LiteralPath $LocalPython -PathType Leaf) {
    # Prefer a project-local interpreter over a stale inherited environment.
    $Python = $LocalPython
} elseif ($env:PACKPILOT_TEST_PYTHON -and
        (Test-Path -LiteralPath $env:PACKPILOT_TEST_PYTHON -PathType Leaf)) {
    $Python = $env:PACKPILOT_TEST_PYTHON
 } elseif (!$InstallDependencies -and (Get-Command python -ErrorAction SilentlyContinue)) {
    $Python = (Get-Command python).Source
} else {
    if ($env:PACKPILOT_TEST_PYTHON) {
        Write-Warning "Eski Python yolu bulunamadi, bu projede yeni ortam olusturulacak: $env:PACKPILOT_TEST_PYTHON"
    }
    $Python = $LocalPython
    $VenvDir = Join-Path $Root '.venv'
    $Launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($Launcher) {
        & $Launcher.Source -3 -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { throw 'Python sanal ortami olusturulamadi (py -3).' }
    } else {
        $Launcher = Get-Command python -ErrorAction SilentlyContinue
        if (!$Launcher) { throw 'Python 3 bulunamadi. Python kurup py -3 komutunu dogrulayin.' }
        & $Launcher.Source -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { throw 'Python sanal ortami olusturulamadi (python).' }
    }
    if (!(Test-Path -LiteralPath $Python -PathType Leaf)) {
        throw "Sanal ortam olusturuldu ancak Python bulunamadi: $Python"
    }
}
Write-Host "Test icin Python: $Python"
if ($InstallDependencies) {
    & $Python -m pip install -r $Requirements | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'Test bagimliliklari yuklenemedi; test basarili sayilmadi.' }
}
& $Python -c 'import pytest, pytestqt, PySide6, cryptography, yaml, pefile, tomlkit, json5, jsonschema, PyInstaller'
if ($LASTEXITCODE -ne 0) {
    throw 'Test bagimliliklari eksik. Bu betigi bir kere -InstallDependencies parametresiyle calistirin.'
}
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = $Root
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
$env:PYTHONUNBUFFERED = '1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$ReportDir = if ($ReportDirectory) { $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ReportDirectory) } else {
    Join-Path $Root 'test-sonuclari'
}
New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$Log = Join-Path $ReportDir "regresyon-$Stamp.log"
$Xml = Join-Path $ReportDir "regresyon-$Stamp.xml"
$StdErr = Join-Path $ReportDir "regresyon-$Stamp.stderr.log"


$env:PACKPILOT_OFFLINE_TESTS = '1'
$Iso = Join-Path $WorkspaceParent ("pp-" + [guid]::NewGuid().ToString('N').Substring(0,10))
New-Item -ItemType Directory -Path $Iso | Out-Null
foreach ($key in @('USERPROFILE','HOME','LOCALAPPDATA','APPDATA','TEMP','TMP')) {
    [Environment]::SetEnvironmentVariable($key,$Iso,'Process')
}
$TestTemp = Join-Path $Iso 'cases'
if ($Mode -in @('Module','QtCombined','Navigation','Modular')) {
function Invoke-TestGroup([string]$Name, [string[]]$Targets) {
    Write-Host "=== $Name ===" -ForegroundColor Cyan
    & $Python tools/run_audit_tests.py -p pytestqt.plugin -q -ra --tb=short @Targets | Out-Host
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "Test grubu basarisiz: $Name (exit=$exitCode)"
    }
}

$fast = @('tests/ui/test_theme_tokens.py', 'tests/ui/test_selected_accent.py', 'tests/ui/test_ui_regressions.py')
$qt = 'tests/ui/test_navigation_responsive_qt.py'
switch ($Mode) {
    'Module' {
        Invoke-TestGroup 'Tema hizli testi' $fast
        # Qt suite in a fresh Python process: Windows exit code is authoritative.
        Invoke-TestGroup 'Qt gezinti testi (ayri surec)' @($qt)
    }
    'QtCombined' {
        # Separate supervised process: prints progress, fails on Windows crash,
        # and cannot block indefinitely if a Qt fixture never accepts close.
        # pytest faulthandler emits a Python stack trace if a test stalls.
        Write-Host '=== Qt birlesik kapanis testi (90 saniye sinir) ===' -ForegroundColor Cyan
        $reportDir = Join-Path $Root 'test-sonuclari'
        New-Item -ItemType Directory -Force -Path $reportDir | Out-Null
        $testTemp = Join-Path $reportDir ("qt-work-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
        $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
        $env:PYTHONUNBUFFERED = '1'
        & $Python 'tools/qt_test_guard.py' --timeout 90 -- `
            $Python 'tools/run_audit_tests.py' -p pytestqt.plugin --basetemp $testTemp `
            -vv -ra --tb=short -o 'faulthandler_timeout=20' @fast $qt | Out-Host
        $exitCode = $LASTEXITCODE
        if ($exitCode -ne 0) {
            throw "Qt birlesik kapanis testi basarisiz (exit=$exitCode)"
        }
    }
    'Navigation' {
        Invoke-TestGroup 'Gezinme modulleri (hizli)' @(
            'tests/ui/test_navigation_module.py',
            'tests/ui/test_navigation_destinations.py',
            'tests/ui/test_compact_navigation_routes.py',
            'tests/ui/test_workflow_mode_ui.py',
            'tests/ui/test_responsive_layout_rules.py'
        )
    }
    'Modular' {
        Invoke-TestGroup 'Tum yeni modul sozlesmeleri (hizli)' @(
            'tests/ui/test_navigation_module.py',
            'tests/ui/test_navigation_destinations.py',
            'tests/ui/test_compact_navigation_routes.py',
            'tests/ui/test_workflow_mode_ui.py',
            'tests/ui/test_responsive_layout_rules.py',
            'tests/ui/test_selected_accent.py',
            'tests/ui/test_precheck_settings_navigation.py',
            'tests/ui/test_theme_tokens.py',
            'tests/ui/test_journal_presentation.py',
            'tests/unit/test_config_persistence.py'
        )
    }
}

    return 0
}
$State = Join-Path $ReportDir 'session.jsonl'
$Action = 'new'
if ($Resume -or $FailedOnly) {
    if (!(Test-Path -LiteralPath $State)) { throw 'Onceki test oturumu bulunamadi.' }
    $Suite = (Get-Content -LiteralPath $State -TotalCount 1 | ConvertFrom-Json).suite
    if ($Suite -notin ($Selections + @('Targeted','Baseline'))) { throw 'Gecersiz test profili.' }
    $Action = if ($Resume) { 'resume' } else { 'failed' }
} elseif ($Mode) { $Suite = $Mode }
Write-Host "Test profili: $Suite ($Action). Kaynak: $Root"
$Arguments = @('tools/run_audit_tests.py', '--maxfail=0','-vv','-ra','--tb=short', ('"--basetemp={0}"' -f $TestTemp),
               '-p','tests.helpers.session', ('"--pp-state={0}"' -f $State), "--pp-suite=$Suite", "--pp-mode=$Action",
               '-p','pytestqt.plugin','-o','faulthandler_timeout=120', ('"--junitxml={0}"' -f $Xml))
if ($Suite -in @('Full','Quick','Standard')) {
    $Arguments += ('--packpilot-suite={0}' -f $Suite.ToLowerInvariant())
} elseif ($Suite -in @('Targeted','Baseline')) {
    $List = if ($Suite -eq 'Targeted') { 'tools/cursor_continuation_scope.txt' } else { 'tools/engineering_baseline_06.txt' }
    $Targets = @(Get-Content $List | Where-Object { $_.Trim() })
    if (!$Targets.Count) { throw 'Bos test listesi.' }
    $Arguments += $Targets
} else {
    $Arguments += ('tests/' + $Suite.ToLowerInvariant())
}
$Process = Start-Process -FilePath $Python -ArgumentList $Arguments `
    -WorkingDirectory $Root -PassThru -NoNewWindow `
    -RedirectStandardOutput $Log -RedirectStandardError $StdErr
# Read only new bytes from the redirected log and echo complete lines to the
# console. Keep redirected output for post-run review; never tail the whole file
# on every tick (the full regression can create a very large log).
$script:LogOffset = [long]0
$script:LineRemainder = ''
$script:Utf8Decoder = [System.Text.Encoding]::UTF8.GetDecoder()
$script:StartedAt = Get-Date
$script:LastStage = 'Henuz tamamlanan test yok'
function Write-TestLine([string]$Line) {
    if ($Line -match '^PP_STAGE ') {
        $script:LastStage = $Line
        Write-Host "$Line | $([int]((Get-Date)-$script:StartedAt).TotalSeconds) s" -ForegroundColor Cyan
    } elseif ($Line -and $Line -notmatch '^PACKAGING_PROGRESS=') {
        Write-Host $Line
    }
}
function Read-LogProgress([switch]$Flush) {
    if (Test-Path -LiteralPath $Log -PathType Leaf) {
        $Stream = [System.IO.File]::Open($Log, [System.IO.FileMode]::Open,
            [System.IO.FileAccess]::Read,
            ([System.IO.FileShare]::ReadWrite -bor [System.IO.FileShare]::Delete))
        try {
            $null = $Stream.Seek($script:LogOffset, [System.IO.SeekOrigin]::Begin)
            $Bytes = New-Object byte[] 65536
            $Chars = New-Object char[] 65536
            while (($Read = $Stream.Read($Bytes, 0, $Bytes.Length)) -gt 0) {
                $script:LogOffset += $Read
                $CharCount = $script:Utf8Decoder.GetChars($Bytes, 0, $Read, $Chars, 0, $false)
                $Text = $script:LineRemainder + ([string]::new($Chars, 0, $CharCount))
                $Lines = $Text -split '\r?\n'
                $script:LineRemainder = $Lines[-1]
                for ($i = 0; $i -lt $Lines.Length - 1; $i++) {
                    Write-TestLine $Lines[$i]
                }
            }
        } finally { $Stream.Dispose() }
    }
    if ($Flush -and $script:LineRemainder) {
        Write-TestLine $script:LineRemainder
        $script:LineRemainder = ''
    }
}
# Holding the native handle allows ExitCode to be queried after process exit.
$null = $Process.Handle
$IdleLimit = 300
$LastProgress = Get-Date
$LastLength = -1
$WasStalled = $false
try {
    while (-not $Process.HasExited) {
        Read-LogProgress
        Start-Sleep -Milliseconds 500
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
    Read-LogProgress -Flush
} finally {
    if (-not $Process.HasExited) {
        Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
    }
}
if ($WasStalled) {
    Add-Content -LiteralPath $StdErr -Value 'TEST_WATCHDOG=NO_PROGRESS_300_SECONDS; run incomplete, not passed'
}
# Refresh the process object after waiting. Some Windows/PowerShell versions
# can report a null ExitCode; treat that as an incomplete run, never success.
$Process.Refresh()
$Code = if ($WasStalled) { 124 } elseif ($null -ne $Process.ExitCode) { [int]$Process.ExitCode } else { 125 }
if ($Code -eq 125) {
    Add-Content -LiteralPath $StdErr -Value 'TEST_EXITCODE_UNAVAILABLE; run incomplete, not passed'
}
$ElapsedTotal = (Get-Date) - $script:StartedAt
Write-Host "OZET: $script:LastStage | $ElapsedTotal"
if ((Get-Item -LiteralPath $StdErr).Length) { Get-Content -LiteralPath $StdErr | Out-Host }
Write-Host "Test cikis kodu: $Code"
Write-Host "Ana gunluk: $Log"
Write-Host "Hata gunlugu: $StdErr"
Write-Host "JUnit (yalniz tamamlanirsa): $Xml"
if ($Code -ne 0) {
    Write-Host "Tam regresyon basarisiz veya tamamlanmadi: exit=$Code. Gunlukler korunuyor." -ForegroundColor Red
    return $Code
}
if ($script:LastStage -eq 'Henuz tamamlanan test yok') {
    Write-Host 'Kesif bitti. Test sonucu uretilmedi.'
} else {
    Write-Host "$Suite test profili exit=0 ile bitti. Atlanan testler raporda ayrica incelenmeli."
}
return 0

}
$Previous = @{}
foreach ($Key in @('USERPROFILE','HOME','LOCALAPPDATA','APPDATA','TEMP','TMP','PACKPILOT_OFFLINE_TESTS','PYTHONPATH','PYTHONIOENCODING','PYTHONUTF8','PYTHONUNBUFFERED','PYTEST_DISABLE_PLUGIN_AUTOLOAD','QT_QPA_PLATFORM')) {
    $Previous[$Key] = [Environment]::GetEnvironmentVariable($Key,'Process')
}
Push-Location
try {
    $Result = Invoke-Regression
    $Code = @($Result)[-1]
    if ($null -eq $Code) { throw 'Test sonucu alinamadi.' }
} finally {
    Pop-Location
    foreach ($Key in $Previous.Keys) { [Environment]::SetEnvironmentVariable($Key,$Previous[$Key],'Process') }
}
exit $Code


