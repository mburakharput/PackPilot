# PackPilot r88 - Windows test entry point. Run from any directory.
[CmdletBinding()]
param(
    [ValidateSet('Quick', 'Module', 'Full', 'QtCombined', 'Navigation', 'Modular')]
    [string]$Mode = 'Quick',
    [string]$PythonPath = ''
)
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $project
if (!(Test-Path 'requirements-test.txt') -or !(Test-Path 'tests')) {
    throw 'PackPilot kaynak kok dosyalari bulunamadi.'
}
if (-not $PythonPath) {
    # PACKPILOT_TEST_PYTHON may point to a shared, externally maintained venv.
    if ($env:PACKPILOT_TEST_PYTHON) {
        $PythonPath = $env:PACKPILOT_TEST_PYTHON
    } else {
        $PythonPath = Join-Path $project '.venv\Scripts\python.exe'
    }
}
if (!(Test-Path -LiteralPath $PythonPath)) {
    throw "Python bulunamadi: $PythonPath. Ilk kurulum: py -3 -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r requirements-test.txt"
}
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONPATH = $project

function Invoke-TestGroup([string]$Name, [string[]]$Targets) {
    Write-Host "=== $Name ===" -ForegroundColor Cyan
    & $PythonPath -m pytest -q -ra --tb=short @Targets
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "Test grubu basarisiz: $Name (exit=$exitCode)"
    }
}

$fast = @('tests/test_theme_tokens_r88.py', 'tests/test_selected_accent_r19.py', 'tests/test_ui_regressions.py')
$qt = 'tests/test_navigation_responsive_qt_132.py'
switch ($Mode) {
    'Quick' {
        Invoke-TestGroup 'Tema hizli testi' $fast
    }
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
        & $PythonPath 'tools/qt_test_guard.py' --timeout 90 -- `
            $PythonPath -m pytest -q -ra --tb=short -o 'faulthandler_timeout=20' @fast $qt
        $exitCode = $LASTEXITCODE
        if ($exitCode -ne 0) {
            throw "Qt birlesik kapanis testi basarisiz (exit=$exitCode)"
        }
    }
    'Navigation' {
        Invoke-TestGroup 'Gezinme modulleri (hizli)' @(
            'tests/test_navigation_module_r88.py',
            'tests/test_primary_navigation_131.py',
            'tests/test_primary_navigation_132.py',
            'tests/test_workflow_mode_ui.py',
            'tests/test_responsive_layout_rules_r88.py'
        )
    }
    'Modular' {
        Invoke-TestGroup 'Tum yeni modul sozlesmeleri (hizli)' @(
            'tests/test_navigation_module_r88.py',
            'tests/test_primary_navigation_131.py',
            'tests/test_primary_navigation_132.py',
            'tests/test_workflow_mode_ui.py',
            'tests/test_responsive_layout_rules_r88.py',
            'tests/test_selected_accent_r19.py',
            'tests/test_precheck_settings_navigation.py',
            'tests/test_theme_tokens_r88.py',
            'tests/test_journal_presentation_r88.py',
            'tests/test_config_persistence_r88.py'
        )
    }
    'Full' {
        Invoke-TestGroup 'Tam pytest (tum testler)' @('.')
    }
}
Write-Host "BASARILI: $Mode" -ForegroundColor Green
