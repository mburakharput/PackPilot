"""Opt-in isolated build candidate runner, Windows Sandbox CLI (Windows 11 24H2+).

Never signs, publishes, executes a guest product on the host, or grants managed
workflow evidence. The operator supplies reviewed, pinned source and SDK trees.
Windows acceptance is required before connecting this experimental runner to
production packaging. A guest-controlled completion marker is NOT attestation.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET

from packpilot_core.errors import IsolationError
from packpilot_core.services.security_service import scan_secrets
from packpilot_core.modules.path_safety import reject_reparse_path, validate_upload_relative_path
from packpilot_core.modules.portable_exe_support import distribution_inventory, inventory_digest
from packpilot_core.modules.windows_pe_structure import validate_pe_structure

MAX_INPUT_BYTES = 8 * 1024**3
MAX_OUTPUT_BYTES = 2 * 1024**3
MAX_FILES = 100_000
MAX_LOG_BYTES = 8 * 1024**2
_MIN_WINDOWS_BUILD = 26100
_PROFILE_ROOTS = frozenset({
    'desktop', 'documents', 'downloads', 'pictures', 'videos', 'music', 'appdata',
    '.ssh', '.gnupg', 'contacts', 'favorites', 'links', 'onedrive',
})
_VERSION = re.compile(r'\d+\.\d+\.\d+(?:\.\d+)?')
_SENSITIVE_INPUT_DIRS = frozenset({
    '.ssh', '.gnupg', '.aws', '.azure', '.kube', '.docker', '.vault',
    '.terraform.d', '.config', 'credentials', 'secrets',
})
_SENSITIVE_INPUT_NAMES = frozenset({
    '.env', '.netrc', '.npmrc', '.pypirc', '.git-credentials',
    'id_rsa', 'id_ed25519', 'id_ecdsa', 'id_dsa', 'credentials.json',
    'service-account.json', 'service-account-key.json', 'token.json',
    'secrets.json', 'secrets.yml', 'secrets.yaml',
})
_SENSITIVE_INPUT_SUFFIXES = frozenset({
    '.pem', '.key', '.pfx', '.p12', '.p8', '.ppk', '.jks', '.keystore',
    '.kdbx', '.gpg', '.asc', '.p7b', '.cer', '.crt',
})


def _rel(value):
    if (not isinstance(value, str) or not value or '\\' in value or '\x00' in value
            or PurePosixPath(value).is_absolute() or any(x in ('', '.', '..') for x in value.split('/'))):
        raise IsolationError('Sandbox göreli yolu geçersiz.')
    validate_upload_relative_path(value)
    for part in value.split('/'):
        if (part[-1] in ' .' or any(ord(c) < 32 or c in '<>:"|?*' for c in part)
                or re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])', part.split('.')[0].rstrip(' '), re.I)):
            raise IsolationError('Sandbox yolu Windows dosya adı kurallarına uymuyor.')
    return value


def _tree(root, *, limit, input_tree=False, metadata_only=False):
    root = reject_reparse_path(Path(root).absolute())
    if not root.is_dir():
        raise IsolationError('Sandbox klasörü bulunamadı.')
    total = count = 0
    def fail(error):
        raise error
    for folder, dirs, files in os.walk(root, followlinks=False, onerror=fail):
        for name in dirs + files:
            path = reject_reparse_path(Path(folder) / name)
            rel = path.relative_to(root).as_posix()
            if input_tree:
                try:
                    _rel(rel)
                except ValueError as exc:
                    raise IsolationError('Sandbox girdisinde kimlik bilgisi veya hassas kaynak yolu reddedildi: ' + rel) from exc
                parts = tuple(part.casefold() for part in PurePosixPath(rel).parts)
                if any(p in {'.git', '.hg', '.svn', '__pycache__', '.pytest_cache', 'appdata', '.cargo', '.rustup', '.m2', '.gradle', '.nuget'} for p in parts):
                    raise IsolationError('Sandbox girdisi temiz, özel bir kaynak/SDK klasörü olmalı: ' + rel)
                filename = path.name.casefold()
                if (any(p in _SENSITIVE_INPUT_DIRS for p in parts)
                        or filename in _SENSITIVE_INPUT_NAMES
                        or filename.startswith('.env.')
                        or path.suffix.casefold() in _SENSITIVE_INPUT_SUFFIXES):
                    raise IsolationError('Sandbox girdisinde kimlik bilgisi, kullanıcı profili veya anahtar olabilecek dosya reddedildi: ' + rel)
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise IsolationError('Sandbox girdisi normal tek bağlantılı dosya değil: ' + rel)
            total += info.st_size
            count += 1
            if total > limit or count > MAX_FILES:
                raise IsolationError('Sandbox dosya veya boyut sınırı aşıldı.')
    return None if metadata_only else distribution_inventory(root)


def fingerprint(root):
    """Read-only digest for a reviewed input directory, not a trust verdict."""
    rows = _tree(root, limit=MAX_INPUT_BYTES, input_tree=True)
    if not rows:
        raise IsolationError('Sandbox girdi klasörü boş.')
    return inventory_digest(rows)


def _copy_pinned(root, dest, expected):
    root = reject_reparse_path(Path(root).absolute())
    rows = _tree(root, limit=MAX_INPUT_BYTES, input_tree=True)
    if not rows or inventory_digest(rows) != expected:
        raise IsolationError('Onaylanan Sandbox girdi özeti eşleşmiyor.')
    if any(f.blocking for f in scan_secrets(root).findings):
        raise IsolationError('Sandbox girdisinde şüpheli gizli bilgi bulundu.')
    dest.mkdir()
    for row in rows:
        src = reject_reparse_path(root / row['path'])
        dst = dest / row['path']
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    if (_tree(dest, limit=MAX_INPUT_BYTES, input_tree=True) != rows
            or _tree(root, limit=MAX_INPUT_BYTES, input_tree=True) != rows):
        raise IsolationError('Sandbox girdisi kopyalanırken değişti.')


def _plan(plan):
    if not isinstance(plan, dict) or type(plan.get('schema')) is not int or plan['schema'] != 1:
        raise IsolationError('Sandbox derleme tarifi şema 1 olmalı.')
    for field in ('source_sha256', 'sdk_sha256'):
        if not isinstance(plan.get(field), str) or not re.fullmatch(r'[a-f0-9]{64}', plan[field]):
            raise IsolationError('Sandbox girdi SHA-256 özeti eksik.')
    exe = _rel(plan.get('tool'))
    out = _rel(plan.get('output_dir'))
    entry = _rel(plan.get('entry'))
    if Path(exe).suffix.casefold() != '.exe' or Path(entry).suffix.casefold() != '.exe':
        raise IsolationError('Sandbox aracı ve ürün girişi EXE olmalı.')
    args = plan.get('args')
    if not isinstance(args, list) or len(args) > 256 or not all(isinstance(a, str) and len(a) <= 4096 and '\x00' not in a for a in args):
        raise IsolationError('Sandbox argüman listesi geçersiz.')
    if plan.get('architecture') not in {'x86', 'x64', 'arm64'}:
        raise IsolationError('Sandbox hedef mimarisi geçersiz.')
    pinned = {k: plan[k] for k in ('schema','source_sha256','sdk_sha256','tool','output_dir','entry','args','architecture')}
    version = plan.get('product_version')
    if version is not None:
        if not isinstance(version, str) or not _VERSION.fullmatch(version):
            raise IsolationError('Sandbox ürün sürümü geçersiz.')
        pinned['product_version'] = version
    return pinned


def _reject_user_profile(path):
    """Refuse the operator profile itself. A temp workspace is not a profile transfer."""
    home = Path.home()
    try:
        relative = Path(path).resolve().relative_to(home.resolve())
    except ValueError:
        return
    if not relative.parts:
        raise IsolationError('Kullanıcı profili Sandbox girdisi olamaz.')
    try:
        Path(path).resolve().relative_to(Path(tempfile.gettempdir()).resolve())
    except ValueError:
        if relative.parts[0].casefold() in _PROFILE_ROOTS:
            raise IsolationError('Kullanıcı profili, token veya özel anahtar klasörü Sandbox girdisi olamaz.')


def _read_product_version(path):
    """Read ProductVersion from the host copy. Missing metadata is not a match."""
    try:
        import pefile
    except ImportError as exc:
        raise IsolationError('PE sürüm alanı okunamadı; ürün kabul edilmedi.') from exc
    try:
        pe = pefile.PE(str(path), fast_load=False)
    except Exception as exc:
        raise IsolationError('PE sürüm alanı okunamadı; ürün kabul edilmedi.') from exc
    try:
        values = {}
        for group in getattr(pe, 'FileInfo', ()) or ():
            for item in group:
                if getattr(item, 'Key', b'') != b'StringFileInfo':
                    continue
                for table in getattr(item, 'StringTable', ()):
                    for key, value in table.entries.items():
                        name = key.decode('utf-8', errors='replace') if isinstance(key, bytes) else str(key)
                        text = value.decode('utf-8', errors='replace') if isinstance(value, bytes) else str(value)
                        values[name.lower()] = text.strip()
        observed = values.get('productversion') or ''
        return observed or None
    except Exception as exc:
        raise IsolationError('PE sürüm alanı okunamadı; ürün kabul edilmedi.') from exc
    finally:
        pe.close()


def _follow_log(path, offset, progress):
    """Surface new guest log bytes. Log text is not a success signal."""
    path = Path(path)
    if not path.exists():
        return offset
    path = reject_reparse_path(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise IsolationError('Sandbox günlüğü normal dosya değil.')
    if before.st_size > MAX_LOG_BYTES:
        raise IsolationError('Sandbox günlük sınırı aşıldı.')
    if before.st_size < offset:
        raise IsolationError('Sandbox günlüğü beklenmedik biçimde kısaldı.')
    if before.st_size == offset:
        return offset
    identity = (before.st_dev, before.st_ino, before.st_nlink)
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as handle:
        opened = os.fstat(handle.fileno())
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino, opened.st_nlink) != identity:
            raise IsolationError('Sandbox günlüğü açılırken değişti.')
        handle.seek(offset)
        chunk = handle.read(before.st_size - offset)
    after = reject_reparse_path(path).lstat()
    if (len(chunk) != before.st_size - offset or (after.st_dev, after.st_ino, after.st_nlink) != identity
            or not before.st_size <= after.st_size <= MAX_LOG_BYTES
            or (after.st_size == before.st_size and after.st_mtime_ns != before.st_mtime_ns)):
        raise IsolationError('Sandbox günlüğü okunurken değişti.')
    line = next((item.strip() for item in reversed(chunk.decode('utf-8', errors='replace').replace('\x00', '').splitlines()) if item.strip()), '')
    if line:
        progress('Sandbox günlüğü: ' + line[:240])
    return before.st_size


def _host_platform():
    return os.name


def _host_windows_build():
    return sys.getwindowsversion().build


def assess_sandbox_host():
    """Report host suitability without launching a session or building on the host."""
    report = {
        'schema': 1,
        'platform': _host_platform(),
        'windows_build': None,
        'minimum_build': _MIN_WINDOWS_BUILD,
        'wsb_cli': None,
        'sandbox_feature_present': False,
        'suitable': False,
        'cpu_quota_supported': False,
        'disk_quota_supported': False,
        'network_default': 'Disable',
        'host_fallback': False,
        'production_pipeline_bound': False,
        'acceptance_verified': False,
        'blocker': None,
    }
    if _host_platform() != 'nt':
        report['blocker'] = 'Windows Sandbox yalnız Windows 11 24H2+ üzerinde çalışır; ana sistemde derleme yapılmadı.'
        return report
    build = _host_windows_build()
    report['windows_build'] = build
    if build < _MIN_WINDOWS_BUILD:
        report['blocker'] = 'Windows Sandbox derlemesi Windows 11 24H2+ gerektirir; ana sistemde derleme yapılmadı.'
        return report
    try:
        report['wsb_cli'] = _windows_cli()
    except IsolationError as exc:
        report['blocker'] = str(exc)
        return report
    root = os.environ.get('SystemRoot')
    feature = Path(root) / 'System32' / 'WindowsSandbox.exe' if root else None
    present = bool(feature and feature.is_file())
    report['sandbox_feature_present'] = present
    report['suitable'] = present
    if not present:
        report['blocker'] = 'Windows Sandbox özelliği bulunamadı; ana sistemde derleme yapılmadı.'
    return report


def bind_sandbox_candidate(report):
    """Expert/Auto binding stays closed. A candidate report is not acceptance."""
    del report
    raise IsolationError('Sandbox adayı gerçek Windows kabulü olmadan Uzman veya Oto Mod hattına bağlanamaz.')


# Constant guest launcher; arguments are JSON data, never interpolated PowerShell code.
# Guest report is advisory. Host validates candidate bytes only after session stop.
_GUEST = r'''
$ErrorActionPreference = 'Stop'
$plan = Get-Content -LiteralPath 'C:\PackPilot\control\plan.json' -Raw -Encoding UTF8 | ConvertFrom-Json
$log = 'C:\PackPilot\out\build.log'
$code = 1
try {
    Copy-Item -LiteralPath 'C:\PackPilot\source' -Destination 'C:\PackPilot\work' -Recurse
    Copy-Item -LiteralPath 'C:\PackPilot\sdk' -Destination 'C:\PackPilot\tools' -Recurse
    Set-Location -LiteralPath 'C:\PackPilot\work'
    $env:PATH = 'C:\PackPilot\tools\bin;' + $env:PATH
    $env:CARGO_HOME = 'C:\PackPilot\cargo-home'
    $env:RUSTUP_HOME = 'C:\PackPilot\rustup-home'
    $tool = Join-Path 'C:\PackPilot\tools' $plan.tool
    $arguments = @($plan.args | ForEach-Object { [string]$_ })
    & $tool @arguments 2>&1 | Out-File -LiteralPath $log -Encoding utf8
    $code = $LASTEXITCODE
    if ($code -eq 0) {
        $product = Join-Path 'C:\PackPilot\work' $plan.output_dir
        Copy-Item -LiteralPath $product -Destination 'C:\PackPilot\out\payload' -Recurse
    }
} catch {
    $code = 1
    $_.Exception.Message | Out-File -LiteralPath $log -Append -Encoding utf8
}
@{exit_code=$code} | ConvertTo-Json -Compress | Set-Content -LiteralPath 'C:\PackPilot\out\result.tmp' -Encoding UTF8
Move-Item -LiteralPath 'C:\PackPilot\out\result.tmp' -Destination 'C:\PackPilot\out\result.json'
'''


def sandbox_xml(source, sdk, control, output, *, memory_mb=4096):
    if type(memory_mb) is not int or not 2048 <= memory_mb <= 32768:
        raise IsolationError('Sandbox bellek sınırı 2048–32768 MB olmalı.')
    folders = [reject_reparse_path(Path(p).absolute()) for p in (source,sdk,control,output)]
    if any(not p.is_dir() for p in folders) or any(a == b or a.is_relative_to(b) or b.is_relative_to(a) for i,a in enumerate(folders) for b in folders[i+1:]):
        raise IsolationError('Sandbox paylaşımları ayrı klasörler olmalı.')
    root = ET.Element('Configuration')
    for tag,value in {'VGpu':'Disable','Networking':'Disable','MemoryInMB':str(memory_mb),
                      'ClipboardRedirection':'Disable','PrinterRedirection':'Disable',
                      'AudioInput':'Disable','VideoInput':'Disable','ProtectedClient':'Enable'}.items():
        ET.SubElement(root, tag).text = value
    mapped = ET.SubElement(root, 'MappedFolders')
    for host, guest, writable in zip(folders, ('source','sdk','control','out'), (False,False,False,True)):
        m = ET.SubElement(mapped, 'MappedFolder')
        ET.SubElement(m,'HostFolder').text = str(host)
        ET.SubElement(m,'SandboxFolder').text = 'C:\\PackPilot\\' + guest
        ET.SubElement(m,'ReadOnly').text = 'false' if writable else 'true'
    ET.SubElement(ET.SubElement(root,'LogonCommand'),'Command').text = r'powershell.exe -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File C:\PackPilot\control\guest.ps1'
    return ET.tostring(root,encoding='unicode')


def _windows_cli():
    if os.name != 'nt' or sys.getwindowsversion().build < _MIN_WINDOWS_BUILD:
        raise IsolationError('Windows Sandbox derlemesi Windows 11 24H2+ gerektirir; ana sistemde derleme yapılmadı.')
    # Do not resolve a project-local or PATH-injected wsb.exe. The official
    # WindowsApps execution alias may itself be a reparse point.
    candidates = []
    for env, suffix in [('LOCALAPPDATA', ('Microsoft','WindowsApps','wsb.exe')), ('SystemRoot',('System32','wsb.exe'))]:
        base = os.environ.get(env)
        if base and Path(base).is_absolute():
            candidates.append(Path(base).joinpath(*suffix))
    for path in candidates:
        if path.is_file():
            return str(path)
    raise IsolationError('Windows Sandbox CLI (wsb.exe) bulunamadı; otomatik kurulum veya ana sistemde derleme yapılmadı.')


def _read_guest_file(path, limit):
    path = reject_reparse_path(path)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > limit:
        raise IsolationError('Sandbox çıktı kaydı güvenli değil veya boyut sınırını aşıyor.')
    from packpilot_core.storage import open_stable_regular
    with open_stable_regular(path) as f:
        data = f.read(limit+1)
    after = path.lstat()
    if len(data) > limit or (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns) != (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns) or after.st_nlink != 1:
        raise IsolationError('Sandbox çıktı kaydı değişti.')
    return data


def _collect(output, plan, destination):
    from packpilot_core.storage import read_json_safe
    result = read_json_safe(output/'result.json', max_bytes=4096)
    if not isinstance(result, dict) or type(result.get('exit_code')) is not int or result['exit_code'] != 0:
        raise IsolationError('Sandbox derlemesi başarılı çıkış kodu bildirmedi.')
    payload = output/'payload'
    rows = _tree(payload, limit=MAX_OUTPUT_BYTES)
    if not rows:
        raise IsolationError('Sandbox ürünü boş.')
    entry = reject_reparse_path(payload/plan['entry'])
    if validate_pe_structure(entry) != plan['architecture']:
        raise IsolationError('Sandbox ürün mimarisi hedefle uyuşmuyor.')
    matches = [row for row in rows if row['path'] == plan['entry']]
    if len(matches) != 1 or matches[0]['size'] <= 0 or not re.fullmatch(r'[a-f0-9]{64}', matches[0]['sha256']):
        raise IsolationError('Sandbox ürün boyutu veya SHA-256 özeti geçersiz.')
    entry_row = matches[0]
    expected_version = plan.get('product_version')
    if expected_version is not None and _read_product_version(entry) != expected_version:
        raise IsolationError('Sandbox ürün sürümü hedefle uyuşmuyor.')
    log = _read_guest_file(output/'build.log', MAX_LOG_BYTES)
    destination.mkdir()  # Never overwrite an existing output.
    try:
        copied = destination/'payload'; copied.mkdir()
        for row in rows:
            target = copied/row['path']; target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(reject_reparse_path(payload/row['path']),target)
        if _tree(copied,limit=MAX_OUTPUT_BYTES) != rows or _tree(payload,limit=MAX_OUTPUT_BYTES) != rows:
            raise IsolationError('Sandbox ürün aktarımı sırasında içerik değişti.')
        copied_entry = copied/plan['entry']
        if validate_pe_structure(copied_entry) != plan['architecture']:
            raise IsolationError('Aktarılan PE mimarisi hedefle uyuşmuyor.')
        if expected_version is not None and _read_product_version(copied_entry) != expected_version:
            raise IsolationError('Aktarılan PE sürümü hedefle uyuşmuyor.')
        (destination/'build.log').write_bytes(log)
        report = {'schema':1,'status':'untrusted_candidate','source_sha256':plan['source_sha256'],
                  'sdk_sha256':plan['sdk_sha256'],'plan_sha256':hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest(),
                  'architecture':plan['architecture'],'entry':plan['entry'],
                  'entry_size':entry_row['size'],'entry_sha256':entry_row['sha256'],
                  'product_version':expected_version,'product_version_verified':expected_version is not None,
                  'inventory':rows,
                  'inventory_sha256':inventory_digest(rows),'build_log_sha256':hashlib.sha256(log).hexdigest(),
                  'execution_authorized':False,'publication_authorized':False,'acceptance_verified':False}
        (destination/'candidate.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        return report
    except Exception:
        # Partial output is not an accepted candidate; leave it for operator review.
        raise


def run_isolated_build(source, sdk, plan, destination, *, approved=False, memory_mb=4096,
                       timeout=900, cancelled=lambda: False, progress=lambda _: None):
    """Run a pinned recipe in a fresh, explicitly owned WSB session; never fall back.

    Output directory must not exist. Quarantine remains if a stop is ambiguous.
    No hard host disk quota is claimed: Windows Sandbox shared folders are writable.
    """
    if approved is not True:
        raise IsolationError('İzole derleme için açık kullanıcı onayı gerekli.')
    plan = _plan(plan)
    if type(timeout) is not int or not 10 <= timeout <= 7200:
        raise IsolationError('Sandbox süre sınırı 10–7200 saniye olmalı.')
    src = reject_reparse_path(Path(source).absolute()); tools = reject_reparse_path(Path(sdk).absolute())
    _reject_user_profile(src); _reject_user_profile(tools)
    cli = _windows_cli()
    dest = reject_reparse_path(Path(destination).absolute(), allow_missing=True)
    if dest.exists() or not dest.parent.is_dir() or any(a == b or a.is_relative_to(b) or b.is_relative_to(a) for a,b in ((src,tools),(src,dest),(tools,dest))):
        raise IsolationError('Kaynak, SDK ve yeni aday klasörü birbirinden ayrı olmalı.')
    run = reject_reparse_path(Path(tempfile.mkdtemp(prefix='packpilot-sandbox-')).absolute())
    if run.is_relative_to(src) or run.is_relative_to(tools):
        run.rmdir()
        raise IsolationError('Sandbox girdisi geçici çalışma alanını kapsayamaz.')
    session = str(uuid.uuid4())
    started = False; stopped = False; confirmed_id = False; connected = None; completed = False
    def command(*args, timeout=60):
        return subprocess.run([cli,*args], cwd=run, capture_output=True, timeout=timeout, check=True)
    try:
        progress('Sandbox girdileri doğrulanıyor.')
        _copy_pinned(src, run/'source', plan['source_sha256'])
        _copy_pinned(tools, run/'sdk', plan['sdk_sha256'])
        if (run/'source'/plan['output_dir']).exists():
            raise IsolationError('Sandbox çıktı dizini kaynakta önceden mevcut; eski çıktı kullanılamaz.')
        if not (run/'sdk'/plan['tool']).is_file():
            raise IsolationError('Onaylı SDK içinde derleme aracı bulunamadı.')
        control = run/'control'; control.mkdir(); output = run/'out'; output.mkdir()
        (control/'plan.json').write_text(json.dumps(plan,ensure_ascii=False),encoding='utf-8')
        (control/'guest.ps1').write_text(_GUEST,encoding='utf-8-sig')
        xml = sandbox_xml(run/'source',run/'sdk',control,output,memory_mb=memory_mb)
        if cancelled():
            raise IsolationError('Sandbox başlatılmadan iptal edildi.')
        progress('Ağ kapalı Windows Sandbox başlatılıyor: '+session)
        started = True  # start can succeed remotely even if CLI times out
        start_result = command('start','--id',session,'--config',xml)
        stdout = start_result.stdout.lower()
        confirmed_id = any(session.encode(encoding) in stdout for encoding in ('ascii','utf-16-le'))
        if not confirmed_id:
            raise IsolationError('Sandbox CLI dönen oturum kimliği beklenen kimlikle eşleşmiyor.')
        connected = subprocess.Popen([cli,'connect','--id',session], cwd=run, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic()+timeout
        log_offset = 0
        while not (output/'result.json').exists():
            if cancelled() or time.monotonic() >= deadline:
                raise IsolationError('Sandbox iptal edildi veya süre sınırı doldu.')
            # Soft monitoring only; no claim of hard host quota.
            _tree(output, limit=MAX_OUTPUT_BYTES + MAX_LOG_BYTES + 4096, metadata_only=True)
            log_offset = _follow_log(output/'build.log', log_offset, progress)
            progress('İzole derleme sonucu bekleniyor: '+session)
            time.sleep(1)
        if cancelled():
            raise IsolationError('Sandbox işlemi iptal edildi.')
        command('stop','--id',session)
        stopped = True
        result = _collect(output, plan, dest)
        completed = True
        return result
    finally:
        if started and not stopped:
            try:
                command('stop','--id',session)
                stopped = confirmed_id
            except Exception:
                # Do not delete a mapped folder while a guest may still write it.
                progress(f'Sandbox kapanışı doğrulanamadı. Oturum: {session}; karantina: {run}')
        if connected is not None and connected.poll() is None:
            connected.terminate()
        if not started or (stopped and completed):
            shutil.rmtree(run)
        elif stopped:
            progress(f'Sandbox başarısız; günlük ve karantina inceleme için saklandı: {run}')
        else:
            raise IsolationError(f'Sandbox kapanışı belirsiz; oturumu denetleyin: {session}; karantina: {run}')
