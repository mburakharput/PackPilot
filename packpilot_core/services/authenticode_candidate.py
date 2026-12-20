"""Explicit, non-destructive Authenticode candidate preparation on Windows.

Never modify the original or a managed receipt. Authenticode changes file bytes;
PackPilot's existing SHA-256/Ed25519 pipeline must independently process the
new candidate before it can be associated with a managed release.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from packpilot_core.errors import SecurityError
from packpilot_core.services.security_service import build_authenticode_sign_command, streaming_sha256
from packpilot_core.modules.path_safety import reject_reparse_path


def _windows_available():
    return os.name == 'nt'


def discover_signtool_candidates():
    """Find installed Windows SDK SignTool paths without requiring PATH edits."""
    if not _windows_available():
        return ()
    candidates = []
    from_path = shutil.which('signtool.exe')
    if from_path:
        candidates.append(Path(from_path))
    roots = []
    for variable in ('WindowsSdkDir',):
        value = os.environ.get(variable)
        if value:
            roots.append(Path(value).expanduser())
    for variable in ('ProgramFiles(x86)', 'ProgramFiles'):
        value = os.environ.get(variable)
        if value:
            roots.append(Path(value) / 'Windows Kits' / '10' / 'bin')
    seen = set()
    for root in roots:
        try:
            if not root.is_dir():
                continue
            versions = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True)
            directories = [root]
            for version in versions:
                directories.extend(version / arch for arch in ('x64', 'arm64', 'x86'))
            for directory in directories:
                path = directory / 'signtool.exe'
                try:
                    path = reject_reparse_path(path.absolute())
                    key = str(path).casefold()
                    if path.is_file() and key not in seen:
                        seen.add(key)
                        candidates.append(path)
                except (OSError, ValueError):
                    continue
        except OSError:
            continue
    return tuple(candidates)


def _powershell_executable():
    """Prefer PowerShell 7 when installed; fall back to Windows PowerShell."""
    candidate = shutil.which('pwsh.exe') or shutil.which('pwsh')
    if candidate:
        path = reject_reparse_path(Path(candidate).expanduser().absolute())
        if path.is_file():
            return path
    system_root = os.environ.get('SystemRoot')
    if system_root:
        path = reject_reparse_path(Path(system_root).absolute() / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe')
        if path.is_file():
            return path
    raise SecurityError('Windows PowerShell doğrulayıcısı bulunamadı.')


def enumerate_code_signing_certificates(*, timeout=15):
    """List eligible current-user and machine code-signing certificates."""
    if not _windows_available():
        raise SecurityError('Windows sertifika deposu yalnız Windows üzerinde denetlenebilir.')
    if type(timeout) is not int or not 1 <= timeout <= 60:
        raise SecurityError('Sertifika denetimi zaman aşımı geçersiz.')
    powershell = _powershell_executable()
    script = ("$ErrorActionPreference='Stop'; $now=Get-Date; "
              "$items=@(foreach($store in @('CurrentUser','LocalMachine')) { "
              "Get-ChildItem ('Cert:\\' + $store + '\\My') | Where-Object { "
              "$_.HasPrivateKey -and $_.NotBefore -le $now -and $_.NotAfter -gt $now -and "
              "($_.EnhancedKeyUsageList | Where-Object { $_.ObjectId.Value -eq '1.3.6.1.5.5.7.3.3' }) "
              "} | ForEach-Object { [pscustomobject]@{store=$store; thumbprint=$_.Thumbprint; subject=$_.Subject; "
              "not_after=$_.NotAfter.ToUniversalTime().ToString('o')} } }); "
              "$items | ConvertTo-Json -Compress")
    raw = _checked_run([str(powershell), '-NoProfile', '-NonInteractive', '-Command', script], timeout=timeout)
    try:
        data = json.loads(raw) if raw.strip() else []
    except (TypeError, ValueError) as exc:
        raise SecurityError('Windows sertifika listesi yanıtı geçersiz.') from exc
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
        raise SecurityError('Windows sertifika listesi yanıtı geçersiz.')
    output = []
    for item in data:
        store, thumbprint = item.get('store'), item.get('thumbprint')
        subject, expires = item.get('subject'), item.get('not_after')
        if (store not in ('CurrentUser', 'LocalMachine')
                or not isinstance(thumbprint, str) or not re.fullmatch(r'[0-9A-Fa-f]{40}', thumbprint)
                or not isinstance(subject, str) or not subject.strip() or not isinstance(expires, str)):
            raise SecurityError('Windows sertifika kaydı geçersiz.')
        output.append({'store': store, 'thumbprint': thumbprint.upper(), 'subject': subject, 'not_after': expires})
    return output


def enumerate_current_code_signing_certificates(*, timeout=15):
    """Compatibility helper returning only CurrentUser store certificates."""
    return [item for item in enumerate_code_signing_certificates(timeout=timeout)
            if item['store'] == 'CurrentUser']


def _checked_run(command, *, timeout, env=None):
    try:
        result = subprocess.run(command, capture_output=True, text=True, errors='replace',
                                timeout=timeout, check=False, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SecurityError('Authenticode aracı çalıştırılamadı: ' + type(exc).__name__) from exc
    # SignTool returns 2 for warnings, including missing timestamp with /tw.
    if result.returncode != 0:
        raise SecurityError('Authenticode işlemi doğrulanamadı; çıkış kodu: ' + str(result.returncode))
    return result.stdout


def _verify_windows_certificate(path, thumbprint, *, timeout):
    system_root = os.environ.get('SystemRoot')
    if not system_root:
        raise SecurityError('Windows sistem klasörü bulunamadı.')
    powershell = _powershell_executable()
    # No user-supplied path or certificate data is interpolated into executable script.
    script = ("$ErrorActionPreference='Stop'; "
              "$s=Get-AuthenticodeSignature -LiteralPath $env:PP_AUTHENTICODE_CANDIDATE; "
              "[pscustomobject]@{status=[string]$s.Status; thumbprint=$s.SignerCertificate.Thumbprint; "
              "timestamp=[bool]$s.TimeStamperCertificate} | ConvertTo-Json -Compress")
    env = dict(os.environ, PP_AUTHENTICODE_CANDIDATE=str(path))
    raw = _checked_run([str(powershell), '-NoProfile', '-NonInteractive', '-Command', script], timeout=timeout, env=env)
    try:
        data = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise SecurityError('Windows sertifika doğrulama yanıtı geçersiz.') from exc
    if (not isinstance(data, dict) or data.get('status') != 'Valid'
            or str(data.get('thumbprint', '')).upper() != thumbprint or data.get('timestamp') is not True):
        raise SecurityError('Sertifika, Windows güven durumu veya zaman damgası eşleşmedi.')


def inspect_authenticode(path, *, timeout=60):
    """Read the real Windows Authenticode state of a file without modifying it."""
    if not _windows_available():
        raise SecurityError('Authenticode doğrulaması Windows gerektirir.')
    target = reject_reparse_path(Path(path).expanduser().absolute())
    if not target.is_file():
        raise SecurityError('Authenticode doğrulanacak dosya bulunamadı.')
    system_root = os.environ.get('SystemRoot')
    if not system_root:
        raise SecurityError('Windows imza doğrulayıcısı bulunamadı.')
    powershell = _powershell_executable()
    script = ("$ErrorActionPreference='Stop'; "
              "$s=Get-AuthenticodeSignature -LiteralPath $env:PP_AUTHENTICODE_CANDIDATE; "
              "[pscustomobject]@{status=[string]$s.Status; thumbprint=$s.SignerCertificate.Thumbprint; "
              "subject=$s.SignerCertificate.Subject; timestamp=[bool]$s.TimeStamperCertificate} | ConvertTo-Json -Compress")
    raw = _checked_run([str(powershell), '-NoProfile', '-NonInteractive', '-Command', script], timeout=timeout,
                       env=dict(os.environ, PP_AUTHENTICODE_CANDIDATE=str(target)))
    try:
        data = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise SecurityError('Windows sertifika doğrulama yanıtı geçersiz.') from exc
    if not isinstance(data, dict):
        raise SecurityError('Windows sertifika doğrulama yanıtı geçersiz.')
    return {'status': str(data.get('status')), 'thumbprint': str(data.get('thumbprint') or '').upper(),
            'subject': str(data.get('subject') or ''), 'timestamped': data.get('timestamp') is True}


def require_authenticode(path, *, thumbprint=None, timeout=60):
    """Fail closed unless the file carries a trusted, timestamped Authenticode signature."""
    if thumbprint is not None and not re.fullmatch(r'[0-9a-fA-F]{40}', str(thumbprint)):
        raise SecurityError('40 haneli sertifika SHA-1 parmak izi gerekli.')
    info = inspect_authenticode(path, timeout=timeout)
    if info['status'] != 'Valid' or not info['timestamped']:
        raise SecurityError('Authenticode imzası Windows tarafından güvenilir ve zaman damgalı doğrulanmadı.')
    if thumbprint and info['thumbprint'] != str(thumbprint).upper():
        raise SecurityError('Authenticode sertifikası beklenen parmak iziyle eşleşmiyor.')
    return {**info, 'sha256': streaming_sha256(Path(path))}


def prepare_authenticode_candidate(*, source, destination, signtool, certificate_thumbprint,
                                  certificate_store='CurrentUser',
                                  confirmed=False, timeout=120):
    """Sign a private copy, verify both Windows trust and the selected certificate,
    then create a new file without overwriting any existing destination.
    """
    if confirmed is not True:
        raise SecurityError('Authenticode ve zaman damgası için açık kullanıcı onayı gerekli.')
    if not _windows_available():
        raise SecurityError('Authenticode aday hazırlama Windows gerektirir.')
    if not isinstance(certificate_thumbprint, str) or not re.fullmatch(r'[0-9a-fA-F]{40}', certificate_thumbprint):
        raise SecurityError('40 haneli sertifika SHA-1 parmak izi gerekli.')
    if certificate_store not in ('CurrentUser', 'LocalMachine'):
        raise SecurityError('Windows sertifika deposu seçimi geçersiz.')
    thumbprint = certificate_thumbprint.upper()
    if type(timeout) is not int or not 1 <= timeout <= 600:
        raise SecurityError('Authenticode zaman aşımı geçersiz.')
    src = reject_reparse_path(Path(source).expanduser().absolute())
    dest = reject_reparse_path(Path(destination).expanduser().absolute(), allow_missing=True)
    tool = reject_reparse_path(Path(signtool).expanduser().absolute())
    if not src.is_file() or src.suffix.casefold() not in {'.exe', '.dll'}:
        raise SecurityError('Normal Windows EXE veya DLL dosyası gerekli.')
    if not tool.is_file() or tool.name.casefold() != 'signtool.exe':
        raise SecurityError('Güvenilir Windows SDK signtool.exe dosyasını seçin.')
    if (dest.exists() or dest == src or dest.suffix.casefold() != src.suffix.casefold()
            or not dest.parent.is_dir()):
        raise SecurityError('Aynı türde yeni ve mevcut olmayan çıktı dosyası gerekli.')
    # Managed jobs are immutable at this boundary; sign the separate candidate,
    # then import/rebuild using the existing verified workflow.
    if any((p / '.job-owner.json').exists() for p in dest.parents):
        raise SecurityError('Yönetilen iş içine haricî Authenticode adayı yazılamaz.')
    from packpilot_core.modules.windows_pe_structure import validate_pe_structure
    dll = src.suffix.casefold() == '.dll'
    architecture = validate_pe_structure(src, dll=dll)
    original_digest = streaming_sha256(src)
    with tempfile.TemporaryDirectory(prefix='.pp-authenticode-', dir=dest.parent) as work:
        staged = Path(work) / ('candidate' + src.suffix.lower())
        shutil.copyfile(src, staged)
        if streaming_sha256(staged) != original_digest or streaming_sha256(src) != original_digest:
            raise SecurityError('Kaynak Authenticode hazırlığı sırasında değişti.')
        cmd = build_authenticode_sign_command(tool, staged, cert_thumbprint=thumbprint,
                                               timestamp_url='https://timestamp.digicert.com',
                                               certificate_store=certificate_store)
        _checked_run(cmd, timeout=timeout)
        signed_digest = streaming_sha256(staged)
        _checked_run([str(tool), 'verify', '/pa', '/all', '/tw', '/v', str(staged)], timeout=timeout)
        _verify_windows_certificate(staged, thumbprint, timeout=timeout)
        if validate_pe_structure(staged, dll=dll) != architecture:
            raise SecurityError('İmzalanan dosyanın mimarisi değişti.')
        digest = streaming_sha256(staged)
        if digest != signed_digest or digest == original_digest or streaming_sha256(src) != original_digest:
            raise SecurityError('İmzalanan çıktı veya kaynak bütünlüğü doğrulanamadı.')
        size = staged.stat().st_size
        # Windows rename fails if the destination exists. POSIX rename would overwrite.
        reject_reparse_path(dest, allow_missing=True)
        try:
            if os.name == 'nt':
                os.rename(staged, dest)
            else:
                os.link(staged, dest)
        except OSError as exc:
            raise SecurityError('Yeni imzalı aday oluşturulamadı; hedef mevcut olabilir veya dosya sistemi desteklemiyor.') from exc
    return dict(path=str(dest), sha256=digest, original_sha256=original_digest, size=size,
                architecture=architecture, certificate_thumbprint=thumbprint,
                certificate_store=certificate_store,
                authenticode_verified=True, ed25519_verified=False,
                execution_authorized=False, publication_authorized=False)
