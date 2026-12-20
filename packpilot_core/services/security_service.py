"""Security, secret scanning, key rotation, Authenticode, SBOM, and isolation service.

Preserves all existing Ed25519 and SHA-256 trust contracts. Never marks an
offline CVE scan as passed, never auto-trusts unattested keys, and never treats
a temporary folder copy as security isolation.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tomllib
import tempfile
import uuid
from urllib.parse import quote
from urllib.request import Request, urlopen
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from packpilot_core.errors import IsolationError, SecurityError
from packpilot_core.models import SecurityFinding, SecurityReport
from packpilot_core.modules.path_safety import has_reparse_or_link, reject_reparse_path

_SKIP_DIRS = frozenset({
    '.git', 'node_modules', 'target', 'dist', 'build', '.venv', 'venv',
    '__pycache__', '.pytest_cache', '.mypy_cache', 'bin', 'obj',
})
_OSV_LOCKFILES = frozenset({'poetry.lock', 'uv.lock', 'Pipfile.lock', 'packages.lock.json',
                            'pubspec.lock', 'gradle.lockfile', 'go.sum', 'pnpm-lock.yaml', 'yarn.lock', 'bun.lock'})

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('GitHub Personal Access Token', re.compile(r'\b(ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,})\b')),
    ('AWS Access Key ID', re.compile(r'\bAKIA[0-9A-Z]{16}\b')),
    ('PEM Private Key', re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |ED25519 )?PRIVATE KEY-----')),
    ('Slack Token', re.compile(r'\bxox[baprs]-[0-9A-Za-z-]{10,}\b')),
    ('Generic Secret Assignment', re.compile(r'(?i)\b(?:api_key|secret_key|access_token|private_key)\s*[:=]\s*["\'][A-Za-z0-9_\-]{20,}["\']')),
)


def streaming_sha256(path: str | Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 in bounded memory chunks for large binaries."""
    if type(chunk_size) is not int or not 1 <= chunk_size <= 16 * 1024 * 1024:
        raise ValueError("SHA-256 parça boyutu geçersiz.")
    target = reject_reparse_path(Path(path).expanduser().absolute())
    digest = hashlib.sha256()
    with target.open('rb') as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def scan_secrets(source: str | Path, *, max_file_bytes: int = 2 * 1024 * 1024, offline_mode: bool = True) -> SecurityReport:
    """Scan a source tree for leaked tokens/keys; blocks PR preview and release on hits."""
    root = reject_reparse_path(Path(source).expanduser().absolute())
    if not root.is_dir():
        raise SecurityError('Güvenlik taraması için geçerli kaynak klasörü gerekli.')
    findings: list[SecurityFinding] = []
    for cur, dirs, files in os.walk(root, followlinks=False):
        base = Path(cur)
        for d in dirs:
            if d not in _SKIP_DIRS and has_reparse_or_link(base / d):
                findings.append(SecurityFinding(category='symlink', severity='high',
                    path=(base / d).relative_to(root).as_posix(),
                    message='Bağlantılı klasör taranmadı.', blocking=True))
        dirs[:] = [
            d for d in sorted(dirs)
            if d not in _SKIP_DIRS and not has_reparse_or_link(base / d)
        ]
        for fname in sorted(files):
            path = base / fname
            if has_reparse_or_link(path):
                findings.append(SecurityFinding(
                    category='symlink',
                    severity='high',
                    path=path.relative_to(root).as_posix(),
                    message='Kaynak içinde sembolik bağlantı veya junction tespit edildi.',
                    blocking=True,
                ))
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size <= 0 or size > max_file_bytes:
                continue
            try:
                raw = path.read_bytes()
            except OSError:
                continue
            if b'\x00' in raw[:4096]:
                continue
            text = raw.decode('utf-8', errors='ignore')
            rel = path.relative_to(root).as_posix()
            for label, pattern in _SECRET_PATTERNS:
                if pattern.search(text):
                    findings.append(SecurityFinding(
                        category='secret',
                        severity='critical',
                        path=rel,
                        message=f'Şüpheli gizli bilgi veya anahtar tespit edildi: {label}',
                        blocking=True,
                    ))
                    break
    return SecurityReport(
        findings=tuple(findings),
        offline_mode=offline_mode,
        cve_scan_completed=False,  # Offline scan never claims CVE verification passed.
    )


def _dependency_inputs(root: Path, *, inventory=False):
    """Find declared inputs without walking generated or linked directories."""
    names = {'requirements.txt', 'package-lock.json', 'Cargo.lock', *_OSV_LOCKFILES}
    if inventory:
        names.update(('packages.lock.json', 'go.sum', 'uv.lock', 'poetry.lock', 'Pipfile.lock',
                      'pubspec.lock', 'gradle.lockfile'))
    def fail_walk(error):
        raise SecurityError('Bağımlılık klasörü okunamadı') from error
    for cur, dirs, files in os.walk(root, followlinks=False, onerror=fail_walk):
        base = Path(cur)
        dirs[:] = [d for d in sorted(dirs) if d not in _SKIP_DIRS and not has_reparse_or_link(base / d)]
        for name in sorted(names.intersection(files)):
            path = reject_reparse_path(base / name)
            if not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
                raise SecurityError(f'Bağımlılık girdisi okunamıyor veya çok büyük: {path.relative_to(root)}')
            yield path
            if name == 'go.sum' and (base / 'go.mod').is_file():
                yield reject_reparse_path(base / 'go.mod')
            if name == 'package-lock.json' and (base / 'package.json').is_file():
                yield reject_reparse_path(base / 'package.json')


def _collect_lockfile_components(root: Path) -> list[dict[str, str]]:
    """Static inventory, not a runtime or complete transitive-dependency proof."""
    components = {}
    def add(name, version, ecosystem, license=''):
        if not isinstance(name, str) or not name.strip() or not isinstance(version, str) or not version.strip():
            raise SecurityError('Bağımlılık adı veya sürümü geçersiz.')
        components.setdefault((ecosystem, name, version), dict(name=name, version=version, ecosystem=ecosystem, license=license))
    for path in _dependency_inputs(root, inventory=True):
        if path.name in ('go.mod', 'package.json'):
            continue  # Context files bind the lockfile; package versions come from the lock.
        try:
            text = path.read_text(encoding='utf-8-sig')
            if path.name == 'requirements.txt':
                for line in text.splitlines():
                    clean = line.split('#', 1)[0].strip()
                    if not clean or clean.startswith('-'):
                        continue
                    match = re.fullmatch(r'([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?\s*==\s*([^\s;*]+)(?:\s*;.*)?', clean)
                    if match:
                        add(match[1], match[2], 'pypi')
                    else:
                        # A requirement constraint is not an installed version.
                        name = re.match(r'[A-Za-z0-9_.-]+', clean)
                        if name:
                            add(name[0], 'unspecified', 'pypi')
            elif path.name == 'package-lock.json':
                doc = json.loads(text)
                if not isinstance(doc, dict):
                    raise ValueError('package-lock nesne değil')
                if isinstance(doc.get('packages'), dict):
                    for key, item in doc['packages'].items():
                        if not key or not isinstance(item, dict) or item.get('link'):
                            continue
                        name = item.get('name') or key.split('node_modules/')[-1]
                        if item.get('version'):
                            add(name, item['version'], 'npm', str(item.get('license', '')))
                elif isinstance(doc.get('dependencies'), dict):
                    pending = [doc['dependencies']]
                    while pending:
                        for name, item in pending.pop().items():
                            if not isinstance(item, dict):
                                raise ValueError('npm bağımlılık kaydı geçersiz')
                            if item.get('version'):
                                add(name, item['version'], 'npm')
                            if isinstance(item.get('dependencies'), dict):
                                pending.append(item['dependencies'])
                else:
                    raise ValueError('npm kilit biçimi desteklenmiyor')
            elif path.name == 'packages.lock.json':
                frameworks = json.loads(text)['dependencies']
                if not isinstance(frameworks, dict):
                    raise ValueError('NuGet hedefleri eksik')
                for packages in frameworks.values():
                    for name, item in packages.items():
                        if item.get('type') != 'Project':
                            add(name, item['resolved'], 'nuget')
            elif path.name == 'go.sum':
                for line in text.splitlines():
                    if not line.strip():
                        continue
                    name, version, checksum = line.split()
                    if not checksum.startswith('h1:') or not version.startswith('v'):
                        raise ValueError('Go özet kaydı geçersiz')
                    add(name, version.removesuffix('/go.mod'), 'golang')
            elif path.name == 'Pipfile.lock':
                lock = json.loads(text)
                for block in ('default', 'develop'):
                    for name, item in lock.get(block, {}).items():
                        pinned = item.get('version', '')
                        add(name, pinned[2:] if pinned.startswith('==') else 'unspecified', 'pypi')
            elif path.name == 'pubspec.lock':
                import yaml
                packages = yaml.safe_load(text).get('packages')
                if not isinstance(packages, dict):
                    raise ValueError('Dart lockfile paket listesi yok')
                for name, item in packages.items():
                    if item.get('source') != 'sdk':
                        add(name, item.get('version'), 'pub')
            elif path.name == 'gradle.lockfile':
                for line in text.splitlines():
                    value = line.strip()
                    if not value or value.startswith('#'):
                        continue
                    match = re.fullmatch(r'([^:#=\s]+):([^:#=\s]+):([^=\s]+)=([^\s]+)', value)
                    if not match:
                        raise ValueError('Gradle lock satırı desteklenmiyor')
                    group, artifact, version, _configuration = match.groups()
                    add(group + ':' + artifact, version, 'maven')
            elif path.name in ('pnpm-lock.yaml', 'yarn.lock', 'bun.lock'):
                for component in _osv_lock_packages(path, path.read_bytes()):
                    add(component['name'], component['version'], 'npm')
            else:
                doc = tomllib.loads(text)
                if not isinstance(doc.get('package'), list):
                    raise ValueError('Cargo.lock paket listesi geçersiz')
                for item in doc.get('package', []):
                    add(item['name'], item['version'], 'cargo' if path.name == 'Cargo.lock' else 'pypi')
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise SecurityError(f'Bağımlılık girdisi doğrulanamadı: {path.relative_to(root)}') from exc
    return [components[key] for key in sorted(components)]


def _osv_lock_packages(path: Path, raw: bytes) -> list[dict[str, str]]:
    """Extract resolved package versions from supported lockfiles or fail closed."""
    text = raw.decode('utf-8-sig')
    rows: set[tuple[str, str, str]] = set()
    def add(name, version, ecosystem):
        if not isinstance(name, str) or not name.strip() or not isinstance(version, str) or not version.strip():
            raise ValueError('Lockfile paket adı/sürümü eksik')
        rows.add((ecosystem, name.strip(), version.strip()))
    if path.name in ('poetry.lock', 'uv.lock'):
        doc = tomllib.loads(text)
        packages = doc.get('package')
        if not isinstance(packages, list) or not packages:
            raise ValueError('Python lockfile paket listesi yok')
        for item in packages:
            if not isinstance(item, dict):
                raise ValueError('Python lockfile paket kaydı geçersiz')
            add(item.get('name'), item.get('version'), 'PyPI')
    elif path.name == 'Pipfile.lock':
        doc = json.loads(text)
        seen_block = False
        for block in ('default', 'develop'):
            packages = doc.get(block, {})
            if not isinstance(packages, dict):
                raise ValueError('Pipfile lock bölümü geçersiz')
            if packages:
                seen_block = True
            for name, item in packages.items():
                version = item.get('version') if isinstance(item, dict) else None
                if not isinstance(version, str) or not version.startswith('==') or not version[2:].strip():
                    raise ValueError('Pipfile lock sürümü exact değil')
                add(name, version[2:], 'PyPI')
        if not seen_block:
            raise ValueError('Pipfile lock bağımlılık listesi boş')
    elif path.name == 'packages.lock.json':
        doc = json.loads(text)
        frameworks = doc.get('dependencies') if isinstance(doc, dict) else None
        if not isinstance(frameworks, dict) or not frameworks:
            raise ValueError('NuGet hedef listesi yok')
        for packages in frameworks.values():
            if not isinstance(packages, dict):
                raise ValueError('NuGet hedef kaydı geçersiz')
            for name, item in packages.items():
                if not isinstance(item, dict):
                    raise ValueError('NuGet paket kaydı geçersiz')
                if item.get('type') != 'Project':
                    add(name, item.get('resolved'), 'NuGet')
    elif path.name == 'pubspec.lock':
        import yaml
        doc = yaml.safe_load(text)
        packages = doc.get('packages') if isinstance(doc, dict) else None
        if not isinstance(packages, dict) or not packages:
            raise ValueError('Dart lockfile paket listesi yok')
        for name, item in packages.items():
            if not isinstance(item, dict) or item.get('source') not in ('hosted', 'sdk'):
                raise ValueError('Dart git/path bağımlılıkları OSV sürüm sorgusunda desteklenmiyor')
            if item.get('source') == 'sdk':
                continue
            add(name, item.get('version'), 'Pub')
    elif path.name == 'gradle.lockfile':
        for line in text.splitlines():
            value = line.strip()
            if not value or value.startswith('#'):
                continue
            match = re.fullmatch(r'([^:#=\s]+):([^:#=\s]+):([^=\s]+)=([^\s]+)', value)
            if not match:
                raise ValueError('Gradle lock satırı desteklenmiyor')
            group, artifact, version, _configuration = match.groups()
            add(group + ':' + artifact, version, 'Maven')
        if not rows:
            raise ValueError('Gradle lockfile boş')
    elif path.name == 'go.sum':
        module_file = path.with_name('go.mod')
        if not module_file.is_file():
            raise ValueError('Go checksum seti için go.mod gerekli')
        module_text = module_file.read_text(encoding='utf-8-sig')
        if not re.search(r'(?m)^module\s+\S+', module_text):
            raise ValueError('Go module kimliği eksik')
        for line in text.splitlines():
            parts = line.split()
            if len(parts) != 3 or not parts[2].startswith('h1:') or not parts[1].startswith('v'):
                raise ValueError('Go checksum satırı geçersiz')
            version = parts[1].removesuffix('/go.mod')
            add(parts[0], version, 'Go')
        if not rows:
            raise ValueError('Go checksum seti boş')
    elif path.name == 'pnpm-lock.yaml':
        import yaml
        doc = yaml.safe_load(text)
        packages = doc.get('packages') if isinstance(doc, dict) else None
        if not isinstance(packages, dict) or not packages:
            raise ValueError('pnpm lockfile paket listesi yok')
        for key in packages:
            value = str(key).lstrip('/')
            match = re.match(r'(?P<name>@[^/]+/[^@/]+|[^@/]+)@(?P<version>[^(/]+)', value)
            if not match:
                match = re.match(r'(?P<name>@[^/]+/[^/]+|[^/]+)/(?P<version>[^(/]+)', value)
            if not match:
                raise ValueError('pnpm paket anahtarı çözümlenemedi')
            add(match.group('name'), match.group('version'), 'npm')
        if not rows:
            raise ValueError('pnpm lockfile çözümlenmiş paket içermiyor')
    elif path.name == 'bun.lock':
        try:
            import json5
            doc = json5.loads(text)
        except ImportError:
            doc = json.loads(text)
        packages = doc.get('packages') if isinstance(doc, dict) else None
        if not isinstance(packages, dict) or not packages:
            raise ValueError('Bun lockfile paket listesi yok')
        for key, item in packages.items():
            if not isinstance(item, list) or not item or not isinstance(item[0], str):
                raise ValueError('Bun paket kaydı geçersiz')
            descriptor = item[0]
            match = re.fullmatch(r'(?P<name>@[^/]+/[^@]+|[^@]+)@(?P<version>[^\s]+)', descriptor)
            if not match:
                raise ValueError('Bun paket sürümü çözümlenemedi')
            version = match.group('version')
            if version.startswith(('workspace:', 'link:', 'file:', 'root:', 'git+', 'github:', 'tarball:')):
                continue
            add(match.group('name'), version, 'npm')
        if not rows:
            raise ValueError('Bun lockfile üçüncü taraf paket içermiyor veya çözümlenemedi')
    elif path.name == 'yarn.lock':
        import yaml
        def selectors(value):
            result = []
            for selector in value.split(', '):
                selector = selector.strip().strip('"\'')
                match = re.match(r'(?P<name>@[^/]+/[^@]+|[^@]+)@.+', selector)
                if not match:
                    raise ValueError('Yarn paket seçicisi çözümlenemedi')
                result.append(match.group('name'))
            return result
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError:
            doc = None
        if re.search(r'(?m)^\s+version\s+["\']', text):
            doc = None  # Yarn Classic uses a non-YAML `version "x"` field.
        if isinstance(doc, dict) and any(key != '__metadata' for key in doc):
            for selector, item in doc.items():
                if selector == '__metadata':
                    continue
                if not isinstance(item, dict) or not isinstance(item.get('version'), str):
                    raise ValueError('Yarn lockfile sürümü eksik')
                for name in selectors(str(selector)):
                    add(name, item['version'], 'npm')
        else:
            current = None
            version = None
            def flush():
                if current is None:
                    return
                if not isinstance(version, str):
                    raise ValueError('Yarn v1 lockfile sürümü eksik')
                for name in selectors(current):
                    add(name, version, 'npm')
            for line in text.splitlines():
                if line and not line[0].isspace() and line.endswith(':'):
                    flush()
                    current, version = line[:-1].strip(), None
                elif current is not None:
                    match = re.match(r'^\s+version\s+["\']?([^"\'\s]+)', line)
                    if match:
                        version = match.group(1)
            flush()
        if not rows:
            raise ValueError('Yarn lockfile çözümlenmiş paket içermiyor')
    else:
        raise ValueError('OSV lockfile adaptörü bulunamadı')
    if not rows or len(rows) > 5000:
        raise ValueError('OSV lockfile bileşen sayısı geçersiz')
    return [{'ecosystem': ecosystem, 'name': name, 'version': version}
            for ecosystem, name, version in sorted(rows)]


def _query_osv(packages: list[dict[str, str]], *, timeout: int) -> list[dict[str, str]]:
    """Query OSV with names and resolved versions only; response must be complete."""
    findings = []
    for offset in range(0, len(packages), 500):
        chunk = packages[offset:offset + 500]
        payload = {'queries': [{'package': {'name': row['name'], 'ecosystem': row['ecosystem']},
                               'version': row['version']} for row in chunk]}
        request = Request('https://api.osv.dev/v1/querybatch',
                          data=json.dumps(payload, separators=(',', ':')).encode('utf-8'),
                          headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                                   'User-Agent': 'PackPilot dependency security audit'}, method='POST')
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read(32 * 1024 * 1024 + 1))
        if not isinstance(data, dict) or not isinstance(data.get('results'), list) or len(data['results']) != len(chunk):
            raise ValueError('OSV yanıt kapsamı eksik')
        for package, result in zip(chunk, data['results']):
            if not isinstance(result, dict) or result.get('next_page_token'):
                raise ValueError('OSV sonucu eksik veya sayfalandırılmış')
            vulns = result.get('vulns', [])
            if not isinstance(vulns, list):
                raise ValueError('OSV bulgu listesi geçersiz')
            for vuln in vulns:
                if not isinstance(vuln, dict) or not isinstance(vuln.get('id'), str) or not vuln['id'].strip():
                    raise ValueError('OSV bulgu kaydı geçersiz')
                findings.append({'package': package['name'], 'version': package['version'],
                                 'id': vuln['id'], 'ecosystem': package['ecosystem']})
    return findings


class _UnsupportedCveInput(ValueError):
    pass


def _prepare_npm_audit_context(lock: dict[str, Any], source_manifest: dict[str, Any], audit_root: Path) -> None:
    """Reconstruct lockfile-bound npm workspaces in a script-free temp tree."""
    packages = lock.get('packages') if isinstance(lock, dict) else None
    if not isinstance(packages, dict) or not isinstance(packages.get(''), dict):
        raise ValueError('npm lockfile root package kaydı eksik')
    root_package = packages['']
    links = [(key, item) for key, item in packages.items()
             if isinstance(item, dict) and item.get('link') is True]
    workspace_declared = bool(source_manifest.get('workspaces') or root_package.get('workspaces'))
    if workspace_declared and not links:
        raise _UnsupportedCveInput('npm workspaces kilit bağlantıları eksik')
    if links and not workspace_declared:
        # Lockfile link entries can describe arbitrary local packages. Require
        # explicit workspace intent before synthesizing their manifests.
        raise _UnsupportedCveInput('npm link kaydı workspace olarak doğrulanamadı')
    workspace_paths: dict[str, dict[str, Any]] = {}
    folded_paths = set()
    for _link_name, link in links:
        resolved = link.get('resolved')
        if not isinstance(resolved, str) or not resolved.strip():
            raise ValueError('npm workspace link hedefi eksik')
        rel = Path(resolved.replace('\\', '/'))
        if (not rel.parts or rel.is_absolute() or any(part in ('', '.', '..') for part in rel.parts)
                or rel.parts[0].casefold() == 'node_modules'):
            raise _UnsupportedCveInput('npm workspace link yolu güvensiz')
        key = rel.as_posix()
        folded = key.casefold()
        if folded in folded_paths:
            continue
        folded_paths.add(folded)
        item = packages.get(key)
        if not isinstance(item, dict) or not isinstance(item.get('name'), str) or not isinstance(item.get('version'), str):
            raise _UnsupportedCveInput('npm workspace link hedefi lockfile içinde eksik')
        workspace_paths[key] = item
    if workspace_declared and not workspace_paths:
        raise _UnsupportedCveInput('npm workspaces çözümlenmiş paket yok')
    root_manifest = {key: root_package[key] for key in
                     ('name', 'version', 'dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies')
                     if key in root_package}
    if not root_manifest.get('name') and isinstance(source_manifest.get('name'), str):
        root_manifest['name'] = source_manifest['name']
    if not root_manifest.get('version') and isinstance(source_manifest.get('version'), str):
        root_manifest['version'] = source_manifest['version']
    if workspace_paths:
        root_manifest['private'] = True
        root_manifest['workspaces'] = sorted(workspace_paths)
    (audit_root / 'package.json').write_text(json.dumps(root_manifest), encoding='utf-8')
    for rel, item in workspace_paths.items():
        workspace_manifest = {key: item[key] for key in
                              ('name', 'version', 'dependencies', 'devDependencies', 'optionalDependencies', 'peerDependencies')
                              if key in item}
        directory = audit_root.joinpath(*Path(rel).parts)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / 'package.json').write_text(json.dumps(workspace_manifest), encoding='utf-8')


def generate_cyclonedx_sbom(source: str | Path, *, app_name: str, version: str) -> dict[str, Any]:
    """Generate a CycloneDX 1.5 JSON SBOM from verified local lockfiles."""
    root = reject_reparse_path(Path(source).expanduser().absolute())
    comps = _collect_lockfile_components(root)
    return {
        'bomFormat': 'CycloneDX',
        'specVersion': '1.5',
        'version': 1,
        'metadata': {
            'timestamp': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'component': {'type': 'application', 'name': app_name, 'version': version},
        },
        'components': [
            {
                'type': 'library',
                'name': c['name'],
                'version': c['version'],
                'purl': f"pkg:{c['ecosystem']}/{quote(c['name'], safe='/')}@{quote(c['version'], safe='')}",
            }
            for c in comps
        ],
    }


def generate_spdx_sbom(source: str | Path, *, app_name: str, version: str) -> dict[str, Any]:
    """Generate an SPDX 2.3 JSON SBOM from verified local lockfiles."""
    root = reject_reparse_path(Path(source).expanduser().absolute())
    comps = _collect_lockfile_components(root)
    return {
        'spdxVersion': 'SPDX-2.3',
        'dataLicense': 'CC0-1.0',
        'SPDXID': 'SPDXRef-DOCUMENT',
        'name': f'{app_name}-{version}',
        'documentNamespace': 'https://packpilot.invalid/spdx/' + uuid.uuid4().hex,
        'creationInfo': {
            'created': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'creators': ['Tool: PackPilot'],
        },
        'packages': [
            {
                'SPDXID': f'SPDXRef-Package-{idx}',
                'name': c['name'],
                'versionInfo': c['version'],
                'downloadLocation': 'NOASSERTION',
                'licenseConcluded': 'NOASSERTION',
                'licenseDeclared': 'NOASSERTION',
                'copyrightText': 'NOASSERTION',
                'filesAnalyzed': False,
            }
            for idx, c in enumerate(comps, 1)
        ],
    }


def create_key_rotation_attestation(
    old_private_key_path: str | Path,
    new_public_pem: bytes,
    *,
    app_id: str,
    sequence: int | None = None,
    bridge_version: str | None = None,
) -> dict[str, Any]:
    """Sign a key-rotation attestation with the previously trusted Ed25519 key."""
    from signing_manager import fingerprint, load_private
    if not isinstance(app_id, str) or not app_id.strip():
        raise SecurityError('Uygulama kimliği gerekli.')
    old_key = load_private(reject_reparse_path(Path(old_private_key_path).absolute()))
    new_pub = serialization.load_pem_public_key(new_public_pem)
    if not isinstance(new_pub, Ed25519PublicKey):
        raise SecurityError('Yeni anahtar Ed25519 açık anahtarı olmalı.')
    new_raw = new_pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    payload = {
        'schema': 1,
        'app_id': app_id,
        'old_fingerprint': fingerprint(old_key),
        'new_fingerprint': hashlib.sha256(new_raw).hexdigest(),
        'new_public_pem': new_public_pem.decode('ascii'),
        'rotated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
    }
    if sequence is not None or bridge_version is not None:
        if (type(sequence) is not int or sequence < 1 or not isinstance(bridge_version, str)
                or not re.fullmatch(r'[0-9]+(?:[.][0-9]+){2,3}', bridge_version)):
            raise SecurityError('Rotasyon sırası veya köprü sürüm geçersiz.')
        payload.update(schema=2, sequence=sequence, bridge_version=bridge_version)
    canonical = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    sig_hex = old_key.sign(canonical).hex()
    return {'payload': payload, 'signature_hex': sig_hex}


def verify_key_rotation_attestation(attestation: dict[str, Any], old_public_pem: bytes, *, expected_app_id: str | None = None) -> dict[str, Any]:
    """Verify authorization and the exact old/new keys; does not enroll trust."""
    try:
        if not isinstance(attestation, dict) or set(attestation) != {'payload', 'signature_hex'}:
            raise ValueError('belge biçimi')
        payload = attestation['payload']
        fields = {'schema', 'app_id', 'old_fingerprint', 'new_fingerprint', 'new_public_pem', 'rotated_at'}
        if isinstance(payload, dict) and payload.get('schema') == 2:
            fields.update(('sequence', 'bridge_version'))
            if (type(payload.get('sequence')) is not int or payload['sequence'] < 1
                    or not isinstance(payload.get('bridge_version'), str)
                    or not re.fullmatch(r'[0-9]+(?:[.][0-9]+){2,3}', payload['bridge_version'])):
                raise ValueError('sıra veya sürüm')
        if not isinstance(payload, dict) or set(payload) != fields or type(payload['schema']) is not int or payload['schema'] not in (1, 2):
            raise ValueError('şema')
        if not isinstance(payload['app_id'], str) or not payload['app_id'].strip() or (expected_app_id is not None and payload['app_id'] != expected_app_id):
            raise ValueError('uygulama kimliği')
        old_pub = serialization.load_pem_public_key(old_public_pem)
        new_pub = serialization.load_pem_public_key(payload['new_public_pem'].encode('ascii'))
        for key, field in ((old_pub, 'old_fingerprint'), (new_pub, 'new_fingerprint')):
            if not isinstance(key, Ed25519PublicKey):
                raise ValueError('Ed25519 gerekli')
            raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            if hashlib.sha256(raw).hexdigest() != payload[field]:
                raise ValueError('anahtar parmak izi')
        if payload['old_fingerprint'] == payload['new_fingerprint']:
            raise ValueError('aynı anahtar')
        if datetime.fromisoformat(payload['rotated_at']).tzinfo is None:
            raise ValueError('zaman dilimi')
        sig = attestation['signature_hex']
        if not isinstance(sig, str) or not re.fullmatch(r'[0-9a-f]{128}', sig):
            raise ValueError('imza biçimi')
        canonical = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
        old_pub.verify(bytes.fromhex(sig), canonical)
        return dict(payload)
    except (ValueError, TypeError, AttributeError, KeyError, InvalidSignature) as exc:
        raise SecurityError('Anahtar rotasyonu doğrulanamadı; eski güven zinciri korunuyor.') from exc


def harden_private_key_acl(key_path: str | Path) -> dict[str, Any]:
    """Restrict Windows NTFS ACL on a private key file to the current user only."""
    target = reject_reparse_path(Path(key_path).expanduser().absolute())
    if not target.is_file():
        raise SecurityError('ACL uygulanacak özel anahtar dosyası bulunamadı.')
    if os.name != 'nt':
        os.chmod(target, 0o600)
        return {'applied': True, 'platform': 'posix', 'mode': '0600'}
    username = os.environ.get('USERNAME', '')
    if not username:
        raise SecurityError('Windows kullanıcı adı belirlenemedi; ACL uygulanamadı.')
    res = subprocess.run(
        ['icacls', str(target), '/inheritance:r', '/grant:r', f'{username}:(R,W)'],
        capture_output=True, text=True, timeout=15, check=False,
    )
    if res.returncode != 0:
        raise SecurityError('Windows ACL uygulanamadı: ' + (res.stderr or res.stdout).strip())
    return {'applied': True, 'platform': 'windows', 'principal': username}


def build_authenticode_sign_command(
    signtool_path: str | Path,
    artifact_path: str | Path,
    *,
    cert_thumbprint: str | None = None,
    timestamp_url: str = 'http://timestamp.digicert.com',
    certificate_store: str = 'CurrentUser',
) -> list[str]:
    """Construct a verified SignTool Authenticode command with RFC3161 timestamping."""
    tool = reject_reparse_path(Path(signtool_path).expanduser().absolute())
    artifact = reject_reparse_path(Path(artifact_path).expanduser().absolute())
    if artifact.suffix.casefold() not in {'.exe', '.dll', '.msi'}:
        raise SecurityError('Authenticode imzalama yalnız EXE/DLL/MSI için desteklenir.')
    if not timestamp_url.startswith(('http://', 'https://')):
        raise SecurityError('Zaman damgası sunucu adresi geçersiz.')
    if certificate_store not in ('CurrentUser', 'LocalMachine'):
        raise SecurityError('Windows sertifika deposu seçimi geçersiz.')
    cmd = [str(tool), 'sign', '/fd', 'SHA256', '/tr', timestamp_url, '/td', 'SHA256']
    if certificate_store == 'LocalMachine':
        cmd.append('/sm')
    if cert_thumbprint:
        if not re.fullmatch(r'[0-9A-Fa-f]{40,64}', cert_thumbprint):
            raise SecurityError('Sertifika parmak izi geçersiz.')
        cmd.extend(['/sha1', cert_thumbprint])
    else:
        cmd.append('/a')
    cmd.append(str(artifact))
    return cmd


def generate_windows_sandbox_config(
    *,
    source_dir: str | Path,
    output_dir: str | Path,
    networking: bool = False,
    memory_mb: int = 4096,
    vgpu: bool = False,
) -> str:
    """Generate a bounded Windows Sandbox (.wsb) XML configuration for isolated builds.

    Note: Copying files into a local temp directory is NOT security isolation.
    Real isolation requires Windows Sandbox or a dedicated VM.
    """
    src = reject_reparse_path(Path(source_dir).expanduser().absolute())
    out = reject_reparse_path(Path(output_dir).expanduser().absolute())
    if src == out or src.is_relative_to(out) or out.is_relative_to(src):
        raise IsolationError('Kaynak ve yazılabilir çıktı klasörleri ayrı olmalı.')
    if not src.is_dir() or not out.is_dir():
        raise IsolationError('İzole derleme için kaynak ve çıktı klasörleri mevcut olmalı.')
    if not 1024 <= int(memory_mb) <= 32768:
        raise IsolationError('İzole derleme bellek sınırı 1024–32768 MB aralığında olmalı.')
    return (
        '<Configuration>\n'
        f'  <VGpu>{"Enable" if vgpu else "Disable"}</VGpu>\n'
        f'  <Networking>{"Enable" if networking else "Disable"}</Networking>\n'
        f'  <MemoryInMB>{int(memory_mb)}</MemoryInMB>\n'
        '  <ClipboardRedirection>Disable</ClipboardRedirection>\n'
        '  <PrinterRedirection>Disable</PrinterRedirection>\n'
        '  <AudioInput>Disable</AudioInput>\n'
        '  <VideoInput>Disable</VideoInput>\n'
        '  <MappedFolders>\n'
        '    <MappedFolder>\n'
        f'      <HostFolder>{xml_escape(str(src))}</HostFolder>\n'
        '      <SandboxFolder>C:\\PackPilot\\source</SandboxFolder>\n'
        '      <ReadOnly>true</ReadOnly>\n'
        '    </MappedFolder>\n'
        '    <MappedFolder>\n'
        f'      <HostFolder>{xml_escape(str(out))}</HostFolder>\n'
        '      <SandboxFolder>C:\\PackPilot\\output</SandboxFolder>\n'
        '      <ReadOnly>false</ReadOnly>\n'
        '    </MappedFolder>\n'
        '  </MappedFolders>\n'
        '</Configuration>\n'
    )


def run_online_cve_audit(source: str | Path, *, allow_network: bool = False, timeout: int = 60) -> dict[str, Any]:
    """Opt-in audit of supported dependency inputs. Failures are not clean results.

    Do not execute project lifecycle scripts or install project dependencies.
    Plain pinned Python inputs are resolved by pip-audit to include transitives.
    """
    import shutil
    root = reject_reparse_path(Path(source).expanduser().absolute())
    result = dict(completed=False, offline=not allow_network, tools_run=[], vulnerabilities=[], errors=[],
                  inputs=[], coverage=[], audited_at=datetime.now(timezone.utc).isoformat())
    if not allow_network:
        return {**result, 'detail': 'Çevrimdışı: CVE taraması çalıştırılmadı.'}
    inputs = list(_dependency_inputs(root))
    unsupported = {'bun.lockb'}
    for cur, dirs, files in os.walk(root, followlinks=False):
        base = Path(cur)
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS and not has_reparse_or_link(base / d)]
        for name in sorted(unsupported.intersection(files)):
            result['errors'].append({'input': (base / name).relative_to(root).as_posix(), 'reason': 'Bu kilit için CVE adaptörü henüz desteklenmiyor'})
    if not inputs:
        return {**result, 'detail': 'Desteklenen bağımlılık girdisi bulunamadı.'}
    for path in inputs:
        rel = path.relative_to(root).as_posix()
        try:
            with reject_reparse_path(path).open('rb') as handle:
                raw_input = handle.read(32 * 1024 * 1024 + 1)
            if len(raw_input) > 32 * 1024 * 1024:
                raise ValueError('Bağımlılık girdisi çok büyük')
            input_digest = hashlib.sha256(raw_input).hexdigest()
        except (OSError, ValueError):
            result['errors'].append({'input':rel,'reason':'Bağımlılık girdisi okunamadı'})
            continue
        if path.name in ('go.mod', 'package.json'):
            result['inputs'].append({'path': rel, 'sha256': input_digest, 'tool': 'lock-manifest-context'})
            continue
        label = {'requirements.txt': 'pip-audit', 'Cargo.lock': 'cargo-audit',
                 'package-lock.json': 'npm-audit'}.get(path.name, 'osv-querybatch')
        tool = ('OSV API' if label == 'osv-querybatch' else
                shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
                if label == 'npm-audit' else shutil.which(label))
        if not tool:
            result['errors'].append({'input': rel, 'reason': 'Denetim aracı kurulu değil', 'tool': label})
            continue
        if label == 'osv-querybatch':
            cmd = None
        elif label == 'pip-audit':
            # Only plain pinned versions; URLs, includes, options and markers
            # are not executed by this optional audit.
            try:
                lines = [x.split('#', 1)[0].strip() for x in raw_input.decode('utf-8-sig').splitlines()]
            except UnicodeError:
                result['errors'].append({'input':rel,'reason':'requirements kodlaması geçersiz'})
                continue
            if any(x and not re.fullmatch(r'[A-Za-z0-9_.-]+==[A-Za-z0-9_.+!-]+', x) for x in lines):
                result['errors'].append({'input': rel, 'reason': 'Tam sabitlenmiş yalın requirements gerekli'})
                continue
            # Resolve the full dependency closure. ``--no-deps`` would audit
            # direct pins only and could incorrectly call that a clean scan.
            cmd = [tool, '--disable-pip', '-r', str(path), '-f', 'json']
        elif label == 'cargo-audit':
            cmd = [tool, 'audit', '--file', str(path), '--json']
        else:
            cmd = [tool, 'audit', '--json', '--ignore-scripts', '--package-lock-only']
        result['tools_run'].append(label)
        try:
            if label == 'osv-querybatch':
                packages = _osv_lock_packages(path, raw_input)
                resolved = [{'ecosystem': row['ecosystem'], 'name': row['name'], 'version': row['version']}
                            for row in packages]
                findings = _query_osv(packages, timeout=timeout)
                if streaming_sha256(path) != input_digest:
                    raise ValueError('Lockfile denetim sırasında değişti')
                result['coverage'].append({'input': rel, 'ecosystem': 'OSV',
                    'resolved_count': len(resolved), 'transitive_scope': 'complete lockfile package set',
                    'resolved_sha256': hashlib.sha256(json.dumps(resolved, sort_keys=True, separators=(',', ':')).encode()).hexdigest()})
                result['vulnerabilities'].extend(dict(tool=label, input=rel, **item) for item in findings)
                result['inputs'].append({'path': rel, 'sha256': input_digest, 'tool': label})
                continue
            with tempfile.TemporaryDirectory(prefix='pp-dependency-audit-') as temporary:
                audit_root = Path(temporary)
                local_input = audit_root / path.name
                local_input.write_bytes(raw_input)
                audit_cmd = [str(local_input) if item == str(path) else item for item in cmd]
                if label == 'npm-audit':
                    lock = json.loads(local_input.read_text(encoding='utf-8-sig'))
                    manifest_path = path.with_name('package.json')
                    source_manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig')) if manifest_path.is_file() else {}
                    _prepare_npm_audit_context(lock, source_manifest, audit_root)
                proc = subprocess.run(audit_cmd, cwd=audit_root, capture_output=True, text=True, timeout=timeout, check=False)
            data = json.loads(proc.stdout)
            if proc.returncode not in (0, 1):
                raise ValueError('denetim çıkış kodu')
            if streaming_sha256(path) != input_digest:
                raise ValueError('Denetim girdisi işlem sırasında değişti')
            if label == 'pip-audit':
                from packaging.version import Version
                rows = data.get('dependencies') if isinstance(data, dict) else None
                if not isinstance(rows, list) or any(not isinstance(row, dict) or not isinstance(row.get('vulns'), list) for row in rows):
                    raise ValueError('pip-audit yanıt biçimi')
                def canonical_name(name):
                    return re.sub(r'[-_.]+', '-', name).lower()
                pins = [(canonical_name(x.split('==', 1)[0]), Version(x.split('==', 1)[1])) for x in lines if x]
                requested = dict(pins)
                if any(requested[n] != v for n,v in pins):
                    raise ValueError('Çakışan Python sürüm kilitleri')
                returned = {}
                for row in rows:
                    if not isinstance(row.get('name'), str) or not isinstance(row.get('version'), str):
                        raise ValueError('Python çözüm ağacında adı/sürümü olmayan bileşen')
                    name = canonical_name(row['name'])
                    if name in returned:
                        raise ValueError('Python çözüm ağacında yinelenen paket')
                    returned[name] = Version(row['version'])
                    if any(not isinstance(v, dict) for v in row['vulns']):
                        raise ValueError('Python CVE kayıt biçimi geçersiz')
                # Every requested direct pin must be represented exactly;
                # extra rows are the resolved transitives audited by pip-audit.
                if not requested or any(returned.get(n) != v for n, v in requested.items()):
                    raise ValueError('Python doğrudan pinleri çözüm ağacında eksik veya farklı')
                resolved = [{'name': name, 'version': str(version)} for name, version in sorted(returned.items())]
                result['coverage'].append({'input': rel, 'ecosystem': 'pypi',
                    'direct_count': len(requested), 'resolved_count': len(resolved),
                    'transitive_count': len(resolved) - len(requested),
                    'resolved_sha256': hashlib.sha256(json.dumps(resolved, sort_keys=True, separators=(',', ':')).encode()).hexdigest()})
                findings = [{'package': row.get('name'), 'id': v.get('id')} for row in rows for v in row['vulns'] if isinstance(v, dict)]
                if any(row.get('skip_reason') for row in rows):
                    raise ValueError('denetlenemeyen Python paketi')
            elif label == 'cargo-audit':
                block = data.get('vulnerabilities', {})
                if not isinstance(block, dict) or not isinstance(block.get('list'), list) or type(block.get('count')) is not int or block['count'] != len(block['list']):
                    raise ValueError('cargo-audit yanıt biçimi')
                findings = [{'package': row.get('package', {}).get('name'), 'id': row.get('advisory', {}).get('id')} for row in block['list']]
            else:
                if not isinstance(data, dict) or data.get('error') or not isinstance(data.get('vulnerabilities'), dict) or not isinstance(data.get('metadata'), dict):
                    raise ValueError('npm audit yanıt biçimi')
                dependency_counts = data['metadata'].get('dependencies')
                if (not isinstance(dependency_counts, dict) or type(dependency_counts.get('total')) is not int
                        or dependency_counts['total'] < 0):
                    raise ValueError('npm audit tam bağımlılık sayacı eksik')
                result['coverage'].append({'input': rel, 'ecosystem': 'npm',
                    'resolved_count': dependency_counts['total'],
                    'transitive_scope': 'npm audit over the complete lockfile/workspace graph',
                    'resolved_sha256': input_digest})
                if any(not isinstance(row, dict) for row in data['vulnerabilities'].values()):
                    raise ValueError('npm eksik bulgu')
                findings = [{'package': name, 'severity': row.get('severity')} for name, row in data['vulnerabilities'].items() if isinstance(row, dict)]
            if any(not isinstance(v, str) or not v.strip() for item in findings for v in item.values()):
                raise ValueError('Eksik CVE kaydı')
            if proc.returncode == 1 and not findings:
                raise ValueError('başarısız denetim, doğrulanmış bulgu yok')
            result['vulnerabilities'].extend(dict(tool=label, input=rel, **item) for item in findings)
            result['inputs'].append({'path':rel,'sha256':input_digest,'tool':label})
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError) as exc:
            # Do not expose arbitrary tool stdout/stderr (may contain credentials).
            reason = ('Bu kilit için CVE adaptörü henüz desteklenmiyor'
                      if isinstance(exc, _UnsupportedCveInput) else type(exc).__name__)
            result['errors'].append({'input': rel, 'tool': label, 'reason': reason})
    # A successful report covers the exact audited input set, not a later tree.
    try:
        current = {p.relative_to(root).as_posix():streaming_sha256(p) for p in _dependency_inputs(root)}
        audited = {row['path']:row['sha256'] for row in result['inputs']}
        if current != audited and not result['errors']:
            result['errors'].append({'reason':'Bağımlılık girdileri denetim sırasında değişti veya kapsam eksik'})
    except (OSError, ValueError):
        result['errors'].append({'reason':'Bağımlılık girdileri yeniden doğrulanamadı'})
    result['completed'] = not result['errors'] and bool(result['inputs'])
    result['detail'] = f"{len(result['tools_run'])} denetim; {len(result['vulnerabilities'])} bulgu; {len(result['errors'])} eksik/hata."
    return result
