<# PackPilot full regression; Windows acceptance is a separate real install run. #>
[CmdletBinding()]
param([switch]$TargetedOnly, [switch]$IncludeFullBaseline, [string]$ReportPath = "", [string]$WorkspaceParent = $env:TEMP)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $Root
$IsoHome = Join-Path ([IO.Path]::GetFullPath($WorkspaceParent)) ("packpilot-regression-" + [guid]::NewGuid().ToString('N'))
$SavedEnv = @{}
$Names = @('USERPROFILE','HOME','LOCALAPPDATA','APPDATA','TEMP','TMP','QT_QPA_PLATFORM','PACKPILOT_OFFLINE_TESTS','PYTHONUTF8','PYTEST_DISABLE_PLUGIN_AUTOLOAD')
foreach ($Name in $Names) { $SavedEnv[$Name] = [Environment]::GetEnvironmentVariable($Name, 'Process') }
if (-not $ReportPath) { $ReportPath = Join-Path $Root 'packpilot-regression.xml' }
$ReportPath = [IO.Path]::GetFullPath($ReportPath)
try {
    New-Item -ItemType Directory -Path $IsoHome | Out-Null
    foreach ($Name in @('USERPROFILE','HOME','LOCALAPPDATA','APPDATA','TEMP','TMP')) { [Environment]::SetEnvironmentVariable($Name, $IsoHome, 'Process') }
    $env:QT_QPA_PLATFORM = 'offscreen'
    $env:PACKPILOT_OFFLINE_TESTS = '1'
    $env:PYTHONUTF8 = '1'
    $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
    python -c "import pytestqt.plugin, PySide6, json5, tomlkit"
    if ($LASTEXITCODE -ne 0) { throw 'PySide6, pytest-qt, json5 and tomlkit required; install requirements-test.txt.' }
    foreach ($Suffix in @('', '_02', '_03', '_04', '_05', '_06')) {
        $Scope = Join-Path $Root ("MUHENDISLIK_TEST_KAPSAMI" + $Suffix + ".txt")
        if (!(Test-Path -LiteralPath $Scope -PathType Leaf) -or !(Get-Content -LiteralPath $Scope -Raw).Trim()) { throw "Missing scope: $Scope" }
    }
    $Baseline = @(Get-Content 'tools/engineering_baseline_06.txt' | Where-Object { $_.Trim() })
    if (!$Baseline.Count) { throw 'Empty engineering baseline' }
    foreach ($Target in $Baseline) {
        if (!(Test-Path -LiteralPath ($Target.Split(":")[0]) -PathType Leaf)) { throw "Missing test: $Target" }
    }
    python -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8-sig'), filename=str(p)) for p in pathlib.Path('.').rglob('*.py') if '__pycache__' not in p.parts]"
    if ($LASTEXITCODE -ne 0) { throw 'Python syntax check failed.' }
    if ($TargetedOnly -and -not $IncludeFullBaseline) {
        $Targets = @(Get-Content 'tools/cursor_continuation_scope.txt' | Where-Object { $_.Trim() })
    } elseif ($TargetedOnly -and $IncludeFullBaseline) {
        $Targets = $Baseline
    } else {
        # Explicit tests plus any historical root test modules; no deselection.
        $Targets = @('tests')
    }
    python tools/run_audit_tests.py -p pytestqt.plugin -q --tb=short --maxfail=0 --basetemp (Join-Path $IsoHome 'pytest-tmp') --junitxml $ReportPath @Targets
    if ($LASTEXITCODE -ne 0) { throw 'Regression failed; inspect the XML report.' }
    Write-Host 'Selected regression scope completed. Review skips; real Windows install/update acceptance is separate.'
} finally {
    foreach ($Name in $Names) { [Environment]::SetEnvironmentVariable($Name, $SavedEnv[$Name], 'Process') }
    # Preserve isolated work directory on disk for forensic review; do not recursively delete unknown output.
    Write-Host "Isolated test workspace: $IsoHome"
    Pop-Location
}


