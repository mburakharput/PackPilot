param(
    [Parameter(Mandatory=$true)][string]$SourceDir,
    [string]$Version = '4.3.4',
    [string]$Python = 'python'
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Bu test yalnız Windows üzerinde çalıştırılır.' }
$SourceDir = (Resolve-Path -LiteralPath $SourceDir).Path
Push-Location $SourceDir
$previousGitSha = $env:GITHUB_SHA
try {
    $gitCommit = (& git -C $SourceDir rev-parse HEAD 2>$null)
    if ($LASTEXITCODE -ne 0 -or $gitCommit -notmatch '^[0-9a-fA-F]{40}$') {
        throw 'Kaynak commit kimliği okunamadı; Git deposu gereklidir.'
    }
    $dirty = (& git -C $SourceDir status --porcelain 2>$null)
    if ($LASTEXITCODE -ne 0 -or $dirty) {
        throw 'Kaynak klasörü değiştirilmiş. Kanıt için temiz Git çalışma ağacı gerekli.'
    }
    $env:GITHUB_SHA = ([string]$gitCommit).ToLowerInvariant()
    if (-not (Test-Path -LiteralPath 'release-config.json')) { throw 'release-config.json eksik' }
    $config = Get-Content 'release-config.json' -Raw | ConvertFrom-Json
    if ($config.version -ne $Version -or $config.asset_prefix -ne 'PlaylistStudio') { throw 'Sürüm / uygulama uyumsuz' }
    & $Python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw 'Kaynak testleri başarısız' }
    & $Python 'packaging/build_windows.py'
    if ($LASTEXITCODE -ne 0) { throw 'Windows derlemesi başarısız' }
    $installer = Join-Path $SourceDir "release/PlaylistStudio-$Version-Setup-x64.exe"
    if (-not (Test-Path -LiteralPath $installer)) { throw 'Setup bulunamadı' }
    $signature = Get-AuthenticodeSignature -FilePath $installer
    Write-Host "Authenticode durumu: $($signature.Status)"
    $evidencePath = Join-Path $SourceDir 'release/windows-build-evidence.json'
    & $Python (Join-Path $PSScriptRoot 'playlist_windows_build_capture.py') --output-dir (Join-Path $SourceDir 'release') --target $evidencePath --version $Version --authenticode-status ([string]$signature.Status)
    if ($LASTEXITCODE -ne 0) { throw 'Derleme kanıtı oluşturulamadı; kurulum testleri başlatılmadı' }
    Write-Host "Derleme kanıtı: $evidencePath"
    if ($signature.Status -ne 'Valid') { Write-Warning 'Geçerli Authenticode imzası yok. Yayın engeli olarak değerlendirin.' }
    Write-Host 'Derleme bitti. Kurulum / yükseltme OTOMATİK BAŞLATILMADI.'
    Write-Host 'Yedeklenmiş, tercihen ayrı bir Windows test makinesinde kurulumu elle doğrulayın.'
} finally { $env:GITHUB_SHA = $previousGitSha; Pop-Location }
