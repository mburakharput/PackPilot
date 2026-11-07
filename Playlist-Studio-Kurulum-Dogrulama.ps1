param(
  [Parameter(Mandatory=$true)][string]$SourceDir,
  [string]$Version = '4.3.4',
  [string]$Python = 'python'
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Yalnız Windows desteklenir.' }
$SourceDir = (Resolve-Path -LiteralPath $SourceDir -ErrorAction Stop).Path
$setup = Join-Path $SourceDir "release\PlaylistStudio-$Version-Setup-x64.exe"
if (-not (Test-Path -LiteralPath $setup -PathType Leaf)) { throw "Setup bulunamadı: $setup" }
$hash = (Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash.ToLowerInvariant()
$sign = Get-AuthenticodeSignature -FilePath $setup
$data = Join-Path $env:LOCALAPPDATA 'SpotifyPlaylistManager'
Write-Host "Setup: $setup"
Write-Host "SHA-256: $hash"
Write-Host "Authenticode: $($sign.Status)"
Write-Host "Kullanıcı veri klasörü: $data"
Write-Host 'Bu betik kurulumu veya kaldırmayı BAŞLATMAZ.'
if (Test-Path -LiteralPath $data -PathType Container) {
  $recordDir = Join-Path $SourceDir 'release\windows-manual-evidence'
  New-Item -ItemType Directory -Path $recordDir -Force | Out-Null
  $before = Join-Path $recordDir 'data-before.json'
  if (-not (Test-Path -LiteralPath $before)) {
    & $Python (Join-Path $PSScriptRoot 'playlist_user_data_guard.py') snapshot --data-dir $data --output $before
    if ($LASTEXITCODE -ne 0) { throw 'Veri kontrol kaydı oluşturulamadı' }
    Write-Host "Ön veri özeti: $before"
  } else { Write-Host "Var olan veri özeti korunuyor: $before" }
} else { Write-Warning 'Kullanıcı veri klasörü henüz yok; temiz kurulum durumu olabilir.' }
Write-Host 'Kurulum testini tercihen yedeklenmiş ayrı Windows test ortamında yapın.'
Write-Host 'Kurulum sonrası veri karşılaştırması için README içindeki komutları kullanın.'
if ($sign.Status -ne 'Valid') { Write-Warning 'Authenticode NotSigned veya geçersiz: resmî yayın engelli.' }
