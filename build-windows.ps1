[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Version,
    [string]$PythonPath = ''
)
$ErrorActionPreference = 'Stop'
if (!$PythonPath) { $PythonPath = $env:PILOTAGE_BUILD_PYTHON }
if (!$PythonPath) { $PythonPath = (Get-Command python.exe -ErrorAction Stop).Source }
& $PythonPath (Join-Path $PSScriptRoot 'tools\build_packpilot_payload.py') --version $Version
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
