"""Technology-neutral delivery identity and measured progress, without publication."""
import hashlib
import json
from pathlib import Path
import re
import struct
from urllib.parse import urlsplit, urlunsplit
from uuid import NAMESPACE_URL, uuid5


def emit_progress(phase, completed=None, total=None, unit=None, **details):
    if completed is not None and (total is None or not 0 <= completed <= total):
        raise ValueError('Invalid measured progress')
    event = dict(phase=phase, completed=completed, total=total, unit=unit, **details)
    event['percent'] = completed * 100 // total if total else None
    print('PACKAGING_PROGRESS=' + json.dumps(event, ensure_ascii=True), flush=True)
    return event


def pe_architecture(path):
    from windows_pe_structure import validate_pe_structure
    # Architecture queries are also used for DLLs and Node native modules.
    return validate_pe_structure(path, dll=None)


def identity(source, name, version, publisher='', github=None, *, project_url='', app_id='', license_file=None, allow_missing_url=False, prefer_publisher=False, fallback_app_id=''):
    config_path = (Path(source) / 'packpilot-package.json' if (Path(source) / 'packpilot-package.json').exists() else Path(source) / 'pilotage-package.json')
    config = json.loads(config_path.read_text(encoding='utf-8-sig')) if config_path.exists() else {}
    if not isinstance(config, dict):
        raise ValueError('pilotage-package.json must be an object')
    from electron_project import inspect_project
    desktop = inspect_project(source) or {}
    owner = (github.split('/')[0] if github and not (prefer_publisher and publisher)
             else publisher or config.get('owner', '') or desktop.get('publisher', ''))
    url = 'https://github.com/' + github if github else project_url or config.get('url', '') or desktop.get('url','')
    if not url:
        package_path = Path(source) / 'package.json'
        if package_path.is_file() and package_path.stat().st_size <= 128 * 1024:
            try:
                package = json.loads(package_path.read_text(encoding='utf-8-sig'))
                repository = package.get('repository', '')
                if isinstance(repository, dict):
                    repository = repository.get('url', '')
                url = package.get('homepage') or (repository.removeprefix('git+') if isinstance(repository, str) else '')
            except (OSError, ValueError, AttributeError):
                pass
    explicit_id = app_id or config.get('app_id') or desktop.get('app_id') or fallback_app_id
    app_id = explicit_id or ''
    description = config.get('description', name)
    for value in (owner, url, app_id, description):
        if not isinstance(value, str) or any(c in value for c in '\r\n\x00"{}'):
            raise ValueError('Invalid package identity')
    if not owner.strip():
        raise ValueError('Yerel proje için yayıncı veya pilotage-package.json owner alanı gerekli.')
    if url:
        if not re.fullmatch(r'https://[^\s]+', url):
            raise ValueError('Proje bağlantısı HTTPS olmalı.')
        parsed = urlsplit(url)
        if not parsed.hostname or parsed.username is not None or parsed.password is not None:
            raise ValueError('Proje bağlantısı geçerli olmalı ve giriş bilgisi içermemeli.')
        canonical_path = parsed.path.rstrip('/')
        if parsed.hostname.lower() == 'github.com':
            canonical_path = canonical_path.removesuffix('.git').lower()
        canonical = urlunsplit(('https', parsed.netloc.lower(), canonical_path, '', ''))
        app_id = explicit_id or str(uuid5(NAMESPACE_URL, canonical))
    elif not (allow_missing_url and explicit_id):
        raise ValueError('Proje bağlantısı HTTPS olmalı.')
    license_value = license_file or config.get('license_file')
    resolved_license = None
    license_digest = None
    if license_value:
        from local_source_prepare import _path_has_link_component
        from path_safety import resolve_existing
        if not isinstance(license_value, (str, Path)):
            raise ValueError('Lisans dosyası yolu geçersiz.')
        candidate = Path(license_value).expanduser()
        if license_file is None and (candidate.is_absolute() or candidate.anchor or '..' in candidate.parts):
            raise ValueError('Proje lisans yolu proje içinde göreli olmalı.')
        if not candidate.is_absolute():
            candidate = Path(source) / candidate
        if _path_has_link_component(candidate):
            raise ValueError('Lisans yolu bağlantı içeremez.')
        candidate = resolve_existing(candidate)
        if (not candidate.is_file() or candidate.suffix.lower() not in {'.txt', '.rtf'}
                or not 0 < candidate.stat().st_size <= 1024 * 1024):
            raise ValueError('Lisans, en fazla 1 MB boyutunda boş olmayan TXT/RTF dosyası olmalı.')
        if license_file is None and not candidate.is_relative_to(resolve_existing(source)):
            raise ValueError('Lisans dosyası proje dışında olamaz.')
        resolved_license = str(candidate)
        license_digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
    preserve_files = config.get('preserve_files', [])
    if not isinstance(preserve_files, list) or any(not isinstance(x, str) for x in preserve_files):
        raise ValueError('preserve_files must be a list of relative file paths')
    install_scope = config.get('install_scope')
    if install_scope is not None and install_scope not in ('current-user', 'machine'):
        raise ValueError('Geçersiz Windows kurulum kapsamı.')
    return dict(name=name, version=version, publisher=owner, url=url, app_id=app_id, description=description,
                preserve_files=preserve_files, license_file=resolved_license, license_sha256=license_digest,
                **({'install_scope': install_scope} if install_scope else {}),
                identity_origin='github' if github else 'local',
                app_id_policy='explicit' if explicit_id else 'canonical-url-uuid')


def measured_sha256(path, phase='sha256'):
    path = Path(path)
    total = path.stat().st_size
    done = 0
    digest = hashlib.sha256()
    emit_progress(phase, 0, total, 'bytes')
    with path.open('rb') as stream:
        while chunk := stream.read(4 * 1024 * 1024):
            digest.update(chunk)
            done += len(chunk)
            emit_progress(phase, done, total, 'bytes')
    return digest.hexdigest()


def delivery_evidence(artifact, metadata, technology, *, setup=False):
    path = Path(artifact)
    windows = path.suffix.lower() == '.exe'
    signature = 'not-applicable'
    if windows:
        import pefile
        pe = pefile.PE(str(path), fast_load=True)
        try:
            certificate = pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_SECURITY']]
            signature = 'not-verified' if certificate.Size else 'unsigned'
        finally:
            pe.close()
    authenticode = None
    if signature == 'not-verified':
        authenticode = observe_authenticode(path)
        signature = authenticode['status']
    return {**metadata, 'technology': technology,
            'architecture': metadata.get('architecture') if setup or not windows else pe_architecture(path),
            'format': 'setup' if setup else 'portable' if windows else 'archive',
            'signature_status': signature, 'installation_verified': False,
            'authenticode': authenticode,
            'release_eligible': False}


def observe_authenticode(path):
    import os
    import shutil
    import subprocess
    from process_tree import run_owned_command
    shell = shutil.which('powershell.exe')
    if os.name != 'nt' or not shell:
        return {'status': 'not-verified', 'reason': 'Windows signature verifier unavailable'}
    script = ('$s=Get-AuthenticodeSignature -LiteralPath $env:PILOTAGE_SIGNATURE_FILE; '
              '@{status=$s.Status.ToString();subject=$s.SignerCertificate.Subject;'
              'thumbprint=$s.SignerCertificate.Thumbprint}|ConvertTo-Json -Compress')
    try:
        result = run_owned_command([shell, '-NoProfile', '-NonInteractive', '-Command', script],
                                   env={**os.environ, 'PILOTAGE_SIGNATURE_FILE': str(Path(path).absolute())},
                                   timeout=30, check=True, capture_output=True, text=True)
        observed = json.loads(result.stdout)
        observed['status'] = {'Valid': 'valid', 'NotSigned': 'unsigned'}.get(
            observed['status'], 'invalid:' + observed['status'])
        return observed
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {'status': 'not-verified', 'reason': str(exc)}


def validate_progress(event):
    done, total = event.get('completed'), event.get('total')
    if done is not None and (type(done) is not int or type(total) is not int
                             or not 0 <= done <= total):
        raise ValueError('Invalid progress counters')
    event['percent'] = done * 100 // total if done is not None and total else None
    return event


def verify_pe_metadata(path, metadata, *, alternate_version=None):
    """Read compiled resources; passing compiler flags is not verification."""
    import pefile
    pe = pefile.PE(str(path))
    try:
        strings = {}
        for block in getattr(pe, 'FileInfo', []):
            for info in block:
                for table in getattr(info, 'StringTable', []):
                    strings.update({key.decode('utf-8', 'replace'): value.decode('utf-8', 'replace').rstrip(' \x00')
                                    for key, value in table.entries.items()})
        resources = getattr(pe, 'DIRECTORY_ENTRY_RESOURCE', None)
        has_icon = bool(resources and any(entry.id == 14 for entry in resources.entries))
        issues = []
        if strings.get('CompanyName') != metadata['publisher']:
            issues.append('CompanyName does not match publisher: observed=' + repr(strings.get('CompanyName')))
        observed = strings.get('ProductVersion', strings.get('FileVersion', ''))
        def version_parts(value):
            parts = value.split('.')
            return parts + ['0'] * (4 - len(parts))
        if observed != alternate_version and version_parts(observed) != version_parts(metadata['version']):
            issues.append('Compiled version does not match requested version: observed=' + repr(observed))
        if metadata.get('name') and strings.get('ProductName') != metadata['name']:
            issues.append('ProductName does not match application name: observed=' + repr(strings.get('ProductName')))
        if not has_icon:
            issues.append('Embedded icon resource missing')
        if issues:
            raise ValueError('; '.join(issues))
        return {'version': observed, 'publisher': strings['CompanyName'], 'embedded_icon': has_icon,
                'pe_machine_architecture': pe_architecture(path)}
    finally:
        pe.close()


def capabilities(technology):
    rows = {
        'python': (['portable-exe', 'inno-setup'], None),
        'windows-suite': (['project-installer'], 'Reviewed Kapcatch Windows installer recipe'),
        'source-windows-setup': (['project-installer'], 'Approved source recipe for local Setup delivery'),
        'electron': (['portable-bundle', 'inno-setup-from-unpacked', 'project-installer'], 'Unpacked runtime required for portable EXE and common Inno; upstream installer fallback explicitly reported'),
        'dotnet': (['portable-exe', 'portable-bundle', 'inno-setup'], None),
        'cpp': (['portable-exe', 'portable-bundle', 'inno-setup'], None),
        'go': (['portable-exe', 'portable-bundle', 'inno-setup'], None),
        'flutter': (['portable-bundle', 'inno-setup'], 'Flutter SDK ve Windows C++ araç zinciri gerekli'),
        'rust': (['portable-exe', 'portable-bundle', 'inno-setup', 'dll-archive', 'raw-wasm-archive', 'web-archive', 'wheel-archive', 'node-addon-archive', 'tauri-bundle-archive', 'leptos-server-archive'], 'Cargo bin hedefi, kilitli bağımlılıklar ve açık runtime kaynakları gerekli; WebView2/DLL çalışma zamanı ayrıca doğrulanmalı'),
        'java': (['jar-war-archive', 'jpackage-app-image', 'inno-setup'], 'Explicit java.main_jar recipe and installed jpackage required for Windows runtime bundle'),
        'web': (['web-archive'], 'Desktop host/runtime recipe required for EXE/Setup'),
        'node': (['web-archive'], 'Desktop host/runtime recipe required for EXE/Setup'),
        'nextjs': (['standalone-or-static-archive'], 'Desktop host/runtime recipe required for EXE/Setup'),
        'browser-extension': (['extension-zip'], 'Browser extension is not a desktop executable'),
    }
    formats, limitation = rows.get(technology, ([], 'No supported adapter'))
    return dict(technology=technology, supported_formats=formats, limitation=limitation,
                common_gates=['source-fingerprint', 'candidate-integrity', 'tests-status',
                              'delivery-sha256', 'signature-status', 'workspace-cleanup'],
                installation_requires_consent=True, release_eligible=False)
