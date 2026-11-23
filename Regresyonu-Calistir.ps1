# PackPilot r438 Windows regresyon - tek komut.
# Ortam olusturulur, bagimliliklar kurulur, pytest ilk hatada durur.
[CmdletBinding()]
param([ValidateSet('Quick','Standard','Full')][string]$Suite = 'Full')
$ErrorActionPreference = 'Stop'
$Runner = Join-Path $PSScriptRoot 'Test-Tam-Regresyon.ps1'
if (-not (Test-Path -LiteralPath $Runner -PathType Leaf)) { throw 'Test-Tam-Regresyon.ps1 bulunamadi.' }
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $Runner -Suite $Suite -InstallDependencies
exit $LASTEXITCODE
