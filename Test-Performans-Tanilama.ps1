param(
    [string]$MediaSistSource,
    [string]$PythonExe,
    [ValidateSet("1", "2", "both")][string]$Selection
)
$ErrorActionPreference = 'Stop'
try {
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'performans_tanilama.py') -PathType Leaf)) {
    throw 'performans_tanilama.py bulunamadı. ZIP dosyasının tamamını bir klasöre çıkartın.'
}
if (-not $MediaSistSource) {
    $MediaSistSource = Read-Host 'MediaSist kaynak klasörünün tam yolunu girin'
}
$MediaSistSource = $MediaSistSource.Trim().Trim('"').Trim("'").Trim()
if (-not (Test-Path -LiteralPath $MediaSistSource -PathType Container)) {
    throw "MediaSist kaynak klasörü bulunamadı: $MediaSistSource"
}
if (-not $PythonExe) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $PythonExe = (& py -3 -c 'import sys; print(sys.executable)' 2>$null | Select-Object -Last 1)
    }
    if (-not $PythonExe) { $PythonExe = 'python' }
}
if (-not $Selection) {
    Write-Host ''
    Write-Host 'Test dosyasi secimi:'
    Write-Host '  1 - Dual Studio 1 (10 test; geciken dosya)'
    Write-Host '  2 - Dual Studio 2 (10 test)'
    Write-Host '  3 - Her iki dosya (20 test)'
    $choice = Read-Host 'Secim [1]'
    if (-not $choice -or $choice -eq '1') { $Selection = '1' }
    elseif ($choice -eq '2') { $Selection = '2' }
    elseif ($choice -eq '3') { $Selection = 'both' }
    else { throw "Gecersiz secim: $choice (1, 2 veya 3 girin)" }
}
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss' 
$reportDir = Join-Path $PSScriptRoot "Tanilama-Raporlari\$stamp"
New-Item -ItemType Directory -Path $reportDir -Force | Out-Null
Write-Host "Python: $PythonExe"
Write-Host "Rapor klasörü: $reportDir"
Write-Host "Üç deneme sırayla çalışacak. Seçim: $Selection"
& $PythonExe -u (Join-Path $PSScriptRoot 'performans_tanilama.py') --source $MediaSistSource --output $reportDir --packpilot-root $PSScriptRoot --selection $Selection
$exitCode = $LASTEXITCODE
Write-Host "Rapor: $(Join-Path $reportDir 'RAPOR.md')"
if ($exitCode -ne 0) { throw "Tanılama tamamlanamadı (kod $exitCode). Rapor ve logları inceleyin." }
exit 0
} catch {
    Write-Host "HATA: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
