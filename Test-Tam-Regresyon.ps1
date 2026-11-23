# PackPilot tam regresyon: proje kokunden calisir, test listesini daraltmaz.
[CmdletBinding()]
param([switch]$InstallDependencies, [ValidateSet('Quick','Standard','Full')][string]$Suite = 'Full', [string]$PythonPath = '', [string]$ReportDirectory = '')
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
Set-Location -LiteralPath $Root
$Requirements = Join-Path $Root 'requirements-test.txt'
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
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$ReportDir = if ($ReportDirectory) { $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ReportDirectory) } else {
    Join-Path $Root 'test-sonuclari'
}
New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$Log = Join-Path $ReportDir "regresyon-$Stamp.log"
$Xml = Join-Path $ReportDir "regresyon-$Stamp.xml"
$StdErr = Join-Path $ReportDir "regresyon-$Stamp.stderr.log"
$TestTemp = Join-Path ([System.IO.Path]::GetTempPath()) "PackPilot-regresyon-$Stamp-$PID"
Write-Host "Test profili: $Suite. Kaynak: $Root"
Write-Host 'Testler asagida canli gosterilir; dosya gunlukleri de saklanir.' -ForegroundColor Cyan
Write-Host '5 dakika yeni log verisi gelmezse watchdog testi basarisiz sayar.'
# -vv writes the current test identifier to the log even when a Qt case hangs.
# pytest's built-in faulthandler prints Python stacks after 120 seconds of a hung test.
$Arguments = @('tools/run_audit_tests.py', ('--packpilot-suite={0}' -f $Suite.ToLowerInvariant()), '-x','-vv','-ra','--tb=short', ('"--basetemp={0}"' -f $TestTemp),
               '-p','pytestqt.plugin','-o','faulthandler_timeout=120', ('"--junitxml={0}"' -f $Xml))
$Process = Start-Process -FilePath $Python -ArgumentList $Arguments `
    -WorkingDirectory $Root -PassThru -NoNewWindow `
    -RedirectStandardOutput $Log -RedirectStandardError $StdErr
# Read only new bytes from the redirected log and echo complete lines to the
# console. Keep redirected output for post-run review; never tail the whole file
# on every tick (the full regression can create a very large log).
$script:LogOffset = [long]0
$script:LineRemainder = ''
$script:Utf8Decoder = [System.Text.Encoding]::UTF8.GetDecoder()
$script:Counts = @{ PASSED = 0; FAILED = 0; ERROR = 0; SKIPPED = 0; XFAIL = 0; XPASS = 0 }
$script:Collected = 0
$script:CurrentTest = ''
$script:StartedAt = Get-Date
function Write-TestLine([string]$Line) {
    if ([string]::IsNullOrWhiteSpace($Line)) { return }
    if ($Line -match '^collected\s+(\d+)\s+items?') {
        $script:Collected = [int]$Matches[1]
    }
    $Color = 'Gray'
    if ($Line -match '^(.+::\S+)\s+(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)(?:\s|$)') {
        $script:CurrentTest = $Matches[1]
        $Status = $Matches[2]
        $script:Counts[$Status]++
        $Color = switch ($Status) {
            'PASSED' { 'Green' }
            'FAILED' { 'Red' }
            'ERROR' { 'Red' }
            'SKIPPED' { 'Yellow' }
            'XFAIL' { 'Yellow' }
            'XPASS' { 'Yellow' }
        }
    } elseif ($Line -match '^(.+::\S+)\s*$') {
        $script:CurrentTest = $Matches[1]
        $Color = 'Cyan'
    } elseif ($Line -match '(?i)\b(ERROR|FAILED|FAILURES|ERRORS)\b') {
        $Color = 'Red'
    } elseif ($Line -match '^=+.*(passed|failed|error|skipped)') {
        $Color = 'Yellow'
    }
    Write-Host $Line -ForegroundColor $Color
    $Finished = $script:Counts.PASSED + $script:Counts.FAILED + $script:Counts.ERROR +
        $script:Counts.SKIPPED + $script:Counts.XFAIL + $script:Counts.XPASS
    if ($Status) {
        $Total = if ($script:Collected) { "/$($script:Collected)" } else { '' }
        $Elapsed = (Get-Date) - $script:StartedAt
        Write-Host ("  >> {0}{1} tamamlandi | {2} gecti, {3} basarisiz, {4} hata, {5} atlandi | {6:hh\:mm\:ss}" -f `
            $Finished, $Total, $script:Counts.PASSED, $script:Counts.FAILED, $script:Counts.ERROR,
            $script:Counts.SKIPPED, $Elapsed) -ForegroundColor DarkGray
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
Write-Host ("OZET: gecen={0}; basarisiz={1}; hata={2}; atlanan={3}; xfail={4}; xpass={5}; sure={6:hh\:mm\:ss}" -f `
    $script:Counts.PASSED, $script:Counts.FAILED, $script:Counts.ERROR, $script:Counts.SKIPPED,
    $script:Counts.XFAIL, $script:Counts.XPASS, $ElapsedTotal) -ForegroundColor Cyan
Write-Host "Test cikis kodu: $Code"
Write-Host "Ana gunluk: $Log"
Write-Host "Hata gunlugu: $StdErr"
Write-Host "JUnit (yalniz tamamlanirsa): $Xml"
if ($Code -ne 0) {
    Write-Host "Tam regresyon basarisiz veya tamamlanmadi: exit=$Code. Gunlukler korunuyor." -ForegroundColor Red
    exit $Code
}
Write-Host "$Suite test profili exit=0 ile bitti. Atlanan testler raporda ayrica incelenmeli."
exit 0
