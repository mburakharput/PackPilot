"""Safely copy a user-selected local project into the ephemeral build workspace."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import json
import hashlib
import os
import re
import argparse
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from path_safety import resolve_existing
import tomllib
import xml.etree.ElementTree as ET
from application_profiles import inspect_profile
from build_recipes import inspect_recipe
from catalog import APPLICATIONS, VERIFIED_BUILD
from technology_detection import detect_project

EXCLUDED = {'.git', '.env', '.venv', 'venv', '__pycache__', '.pytest_cache',
            'node_modules', 'dist', 'build', 'output', 'release', 'installer-output',
            '.test-tmp', '.validation', 'local-state', 'Jobs', 'coverage', 'htmlcov', '.idea', '.vscode', '.tox',
            '.mypy_cache', '.ruff_cache', '.next', '.ssh', '.aws', '.azure',
            '.gnupg', '.config', 'secrets', 'private_keys', 'credentials', 'credential', 'auth'}
EXCLUDED_NAMES = {name.casefold() for name in EXCLUDED}
SENSITIVE_SUFFIXES = {'.pem', '.key', '.pfx', '.p12', '.sqlite', '.db'}
SENSITIVE_NAMES = {'.npmrc', '.pypirc', '.netrc', 'credentials.json', 'secrets.json',
                   'id_rsa', 'id_ed25519', 'id_ecdsa', 'known_hosts',
                   'pytest-r88.log', 'pytest-r88.xml', '.coverage'}
PROJECT_MARKERS = ('packpilot-package.json', 'pilotage-package.json', 'pyproject.toml', 'setup.py', 'setup.cfg', 'requirements.txt',
                   'Pipfile', 'PACKAGE_INFO.json', 'package.json', 'manifest.json', 'release-config.json',
                   'pnpm-workspace.yaml', 'Cargo.toml', 'pom.xml',
                   'build.gradle', 'build.gradle.kts', 'CMakeLists.txt',
                   'Makefile', '.git')
PROJECT_MARKER_GLOBS = ('*.csproj', '*.fsproj', '*.vbproj', '*.sln', '*.slnx', '*.vcxproj')
IDENTITY_FIELDS = ('name', 'app', 'app_id', 'application', 'app_name', 'appName',
                   'application_name', 'product', 'product_name', 'productName',
                   'display_name', 'displayName', 'asset_prefix')
SOURCE_RECEIPT_NAME = '.paketleme-source.json'
SOURCE_RELEASE_PACKAGE = 'src/release'
SOURCE_RELEASE_MARKERS = ('src/__init__.py', SOURCE_RELEASE_PACKAGE + '/__init__.py')


def _read_project_json(path):
    if path.is_symlink() or not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _normalized_identity(value):
    return re.sub(r'[^a-z0-9]+', '', value.casefold())


def _is_link_or_junction(path):
    path = Path(path)
    return path.is_symlink() or getattr(path, 'is_junction', lambda: False)()


def _path_has_link_component(path):
    from path_safety import reject_reparse_path
    try:
        reject_reparse_path(Path(path).absolute(), allow_missing=True)
        return False
    except (OSError, ValueError):
        return True


def _identity_values(root, profile):
    values = []
    for filename in ('metadata/PACKAGE_INFO.json', 'PACKAGE_INFO.json', 'release-config.json', 'package.json', 'manifest.json'):
        data = _read_project_json(root / filename)
        for field in IDENTITY_FIELDS:
            value = data.get(field)
            if isinstance(value, str) and value.strip() and not value.startswith('__MSG_'):
                values.append({'field': filename + ':' + field, 'value': value.strip()})
    observed = profile.get('observed_identity', {})
    for field in ('installer_name', 'package_name'):
        value = observed.get(field)
        if (isinstance(value, str) and value.strip()
                and not re.fullmatch(r'\{#?[A-Za-z0-9_]+\}', value.strip())):
            values.append({'field': 'profile:' + field, 'value': value.strip()})
    return values


def _project_dependencies(root, *, scan_dotnet=True):
    root = Path(root)
    names = set()
    package = _read_project_json(root / 'package.json')
    for section_name in ('dependencies', 'devDependencies', 'optionalDependencies'):
        section = package.get(section_name, {})
        if isinstance(section, dict):
            names.update(name for name in section if isinstance(name, str))

    for path in sorted(root.glob('requirements*.txt')):
        if path.is_symlink() or not path.is_file():
            continue
        for line in path.read_text(encoding='utf-8-sig', errors='replace').splitlines():
            line = line.partition('#')[0].strip()
            match = re.match(r'^([A-Za-z0-9][A-Za-z0-9_.-]*)', line)
            if match:
                names.add(match.group(1))
    pyproject = root / 'pyproject.toml'
    if pyproject.is_file() and not pyproject.is_symlink():
        try:
            data = tomllib.loads(pyproject.read_text(encoding='utf-8-sig'))
            project = data.get('project', {})
            for requirement in project.get('dependencies', []):
                match = re.match(r'^\s*([A-Za-z0-9][A-Za-z0-9_.-]*)', requirement)
                if match:
                    names.add(match.group(1))
        except (OSError, UnicodeError, tomllib.TOMLDecodeError, AttributeError, TypeError):
            pass

    for path in (root.rglob('*.csproj') if scan_dotnet else ()):
        if path.is_symlink() or any(part in EXCLUDED_NAMES for part in path.relative_to(root).parts):
            continue
        try:
            tree = ET.parse(path)
        except (OSError, ET.ParseError):
            continue
        for node in tree.iter():
            if node.tag.rsplit('}', 1)[-1] == 'PackageReference':
                value = node.attrib.get('Include') or node.attrib.get('Update')
                if value:
                    names.add(value)

    pom = root / 'pom.xml'
    if pom.is_file() and not pom.is_symlink():
        try:
            tree = ET.parse(pom)
            for node in tree.iter():
                if node.tag.rsplit('}', 1)[-1] == 'artifactId' and node.text:
                    names.add(node.text.strip())
        except (OSError, ET.ParseError):
            pass
    for gradle_name in ('build.gradle', 'build.gradle.kts'):
        gradle = root / gradle_name
        if gradle.is_file() and not gradle.is_symlink():
            text = gradle.read_text(encoding='utf-8-sig', errors='replace')
            names.update(re.findall(r'(?:implementation|api|compileOnly|runtimeOnly)\s*\(?["\']([^"\']+)', text))
    cmake = root / 'CMakeLists.txt'
    if cmake.is_file() and not cmake.is_symlink():
        text = cmake.read_text(encoding='utf-8-sig', errors='replace')
        names.update(re.findall(r'(?im)^\s*find_package\s*\(\s*([A-Za-z0-9_+.-]+)', text))
    return sorted(names, key=str.casefold)


def inspect_project(entry, app):
    """Resolve one selected file through the app profile and read-only detectors."""
    if app not in APPLICATIONS.values():
        # Read-only inspection also accepts actual user-registered projects.
        # Registration is not a build/sign/release authorization; legacy
        # local_delivery and workflow routes still fail closed.
        from project_registry import load, registry_path
        if not any(item['id'] == app and item.get('enabled') for item in load(registry_path())):
            raise ValueError('Seçili uygulama için kayıtlı proje profili bulunamadı')
    root = project_root_for_entry(entry)
    detected = detect_project(root)
    if detected['issues']:
        raise ValueError('Proje yapılandırması okunamadı: ' + detected['issues'][0])
    existing, missing = inspect_recipe(root, app)
    if missing:
        raise ValueError('Seçilen kaynak uygulama profiliyle uyuşmuyor veya dosyaları eksik: '
                         + ', '.join(missing))

    profile = inspect_profile(app, root)
    identity_values = _identity_values(root, profile)
    aliases = {_normalized_identity(app)}
    aliases.update(_normalized_identity(name) for name, slug in APPLICATIONS.items() if slug == app)
    try:
        from github_sync import REPOSITORIES
        aliases.add(_normalized_identity(REPOSITORIES[app].split('/', 1)[1]))
    except (KeyError, ImportError):
        pass
    for item in identity_values:
        observed = _normalized_identity(item['value'])
        if observed and not any(alias and observed == alias for alias in aliases):
            raise ValueError('Proje kimliği seçili uygulamayla uyuşmuyor: ' + item['field'])
    if not identity_values:
        raise ValueError('Kaynakta seçili uygulamayı doğrulayan proje adı veya kimlik bilgisi bulunamadı')

    version = None
    declared = profile.get('declared_versions', {})
    declared_values = {value for value in declared.values() if isinstance(value, str) and value}
    if len(declared_values) == 1:
        version = next(iter(declared_values))
    if version is None:
        for filename in ('release-config.json', 'metadata/PACKAGE_INFO.json', 'PACKAGE_INFO.json', 'package.json', 'manifest.json'):
            candidate = _read_project_json(root / filename).get('version')
            if isinstance(candidate, str) and candidate.strip():
                version = candidate.strip()
                break

    entry_path = resolve_existing(Path(entry).expanduser())
    try:
        relative_entry = entry_path.relative_to(root).as_posix()
    except ValueError as exc:
        raise ValueError('Seçilen giriş dosyası belirlenen proje kökünün dışında') from exc
    dependencies = _project_dependencies(root, scan_dotnet=app != 'packpilot')
    test_recipe = None
    test_problem = None
    try:
        from test_recipes import describe
        test_recipe = describe(root, app, version or '')
    except (OSError, ValueError, KeyError) as exc:
        test_problem = str(exc)
    technologies = detected['technologies']
    catalog_name = next((name for name, slug in APPLICATIONS.items() if slug == app), '')
    if not catalog_name:
        from project_registry import load, registry_path
        catalog_name = next((item['name'] for item in load(registry_path())
                             if item['id'] == app and item.get('enabled')), '')
    if not catalog_name:
        raise ValueError('Seçili uygulama için kayıtlı proje profili bulunamadı')
    return {
        'app': app,
        'application_name': catalog_name,
        'application_identity': {'status': 'profile-validated', 'evidence': identity_values,
                                 'profile_files': existing},
        'project_root': str(root),
        'entrypoint': relative_entry,
        'version': version,
        'technology': {'primary': detected['primary'], 'all': technologies,
                       'root': detected['root_technologies'],
                       'additional': detected['additional_technologies'],
                       'engine_candidates': detected['engine_candidates'],
                       'build_verified': False},
        'packaging_configuration': {'recipes': existing,
                                    'build_entrypoints': detected['build_entrypoints'],
                                    'installer_recipes': detected['installer_recipes']},
        'dependencies': dependencies,
        'test_recipe': test_recipe,
        'test_problem': test_problem,
        'profile_build_supported': app in VERIFIED_BUILD,
    }


def project_root_for_entry(entry):
    entry = Path(entry).expanduser()
    if _path_has_link_component(entry):
        raise ValueError('Giriş yolu sembolik bağlantı veya junction içeremez')
    entry = resolve_existing(entry)
    if not entry.is_file():
        raise ValueError('Seçilen giriş noktası bir dosya olmalıdır')
    if entry.name == 'main.py' and entry.parent.name not in {'src', 'app', 'desktop', 'packaging'}:
        return entry.parent
    for candidate in (entry.parent, *entry.parent.parents):
        if (any((candidate / marker).exists() and not (candidate / marker).is_symlink()
                for marker in PROJECT_MARKERS)
                or any(not marker.is_symlink() for pattern in PROJECT_MARKER_GLOBS
                       for marker in candidate.glob(pattern))):
            return candidate
    return entry.parent


def _is_excluded(name):
    lowered = name.casefold()
    return (lowered in EXCLUDED_NAMES or lowered == SOURCE_RECEIPT_NAME or lowered in SENSITIVE_NAMES or lowered == '.env'
            or lowered.startswith('.env.') or lowered.endswith('.tsbuildinfo')
            or Path(name).suffix.lower() in SENSITIVE_SUFFIXES)


def _required_local_package_files(root):
    """Allow only verified, required local packages through excluded output dirs.

    Normal build/dist output remains excluded. A private package archive in a
    SHA-256 manifest and an exact wheel required by requirements.txt are the
    only exceptions. Their bytes are included in the source-copy receipt.
    """
    root = Path(root)
    result = set()
    if (root / 'packpilot-test-wheels.json').is_file():
        from test_local_package_sources import verified_sources
        result.update(record['path'].relative_to(root).as_posix()
                      for record in verified_sources(root))
    from test_wheel_recovery import wheel_candidates
    from project_test_environment import _PINNED
    # Source copying must not impose stricter requirements parsing than source
    # inspection. Unsupported pip syntax is handled later by test preparation.
    for filename in ('requirements.txt', 'requirements-test.txt', 'requirements-dev.txt'):
        path = root / filename
        if not path.is_file() or path.is_symlink() or path.is_junction() or path.stat().st_size > 256 * 1024:
            continue
        for line in path.read_text(encoding='utf-8-sig', errors='replace').splitlines():
            match = _PINNED.fullmatch(line.partition('#')[0].strip())
            if match:
                for candidate in wheel_candidates(root, match.group(1), match.group(2)):
                    result.add(candidate.relative_to(root).as_posix())
    return frozenset(result)


def _source_release_package(root):
    """Distinguish a real Python source package from a generated release tree."""
    # Its descendants still pass the ordinary secret, cache and link checks.
    for name in SOURCE_RELEASE_MARKERS:
        path = root / name
        if not path.is_file() or any(_is_link_or_junction(p)
                                     for p in (path, *path.parents) if p != root and root in p.parents):
            return False
    return True


def _file_manifest(root, *, heartbeat=None, excluded_root_directories=()):
    root = Path(root)
    files = {}
    total_bytes = 0
    pending_paths = []
    local_packages = _required_local_package_files(root)
    source_release_package = _source_release_package(root)
    for current, directories, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        retained = []
        for name in directories:
            path = current_path / name
            if current_path == root and name in excluded_root_directories:
                continue
            if _is_link_or_junction(path):
                raise ValueError('Kaynakta sembolik bağlantı veya junction bulundu; güvenlik için işlem durduruldu')
            relative_dir = path.relative_to(root).as_posix()
            # Cargo target is a compiler cache, not a source input. Scope the
            # exclusion to actual Cargo roots so Java target semantics remain intact.
            if name.casefold() == 'target' and (current_path / 'Cargo.toml').is_file():
                continue
            if source_release_package and relative_dir == SOURCE_RELEASE_PACKAGE:
                retained.append(name)
                continue
            if not _is_excluded(name) or any(
                    item.startswith(relative_dir + '/') for item in local_packages):
                retained.append(name)
        directories[:] = sorted(retained)
        for name in filenames:
            path = current_path / name
            if _is_link_or_junction(path):
                raise ValueError('Kaynakta sembolik bağlantı veya junction bulundu; güvenlik için işlem durduruldu')
            relative = path.relative_to(root)
            # When an excluded output directory is retained solely for one
            # verified package, other files in that directory stay excluded.
            if (relative.parts and relative.parts[0].casefold() in EXCLUDED_NAMES
                    and relative.as_posix() not in local_packages):
                continue
            if _is_excluded(name) and relative.as_posix() not in local_packages:
                if (len(relative.parts) != 4 or relative.parts[:2] != ('assets', 'release-trust')
                        or name != 'publisher-public.pem'):
                    continue
                from owned_workspace import _is_ed25519_public_pem
                if not _is_ed25519_public_pem(path):
                    raise ValueError('Yayın güven dosyası yalnızca Ed25519 açık anahtarı içermeli')
            if not path.is_file():
                continue
            pending_paths.append(path)
    def _hash_one(path):
        before = path.stat()
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (
                after.st_size, after.st_mtime_ns, after.st_ino):
            raise ValueError('Kaynak kopyalanırken dosya değişti; işlem durduruldu')
        return path.relative_to(root).as_posix(), {'sha256': digest.hexdigest(), 'size': after.st_size}

    pending_paths.sort(key=lambda p: p.relative_to(root).as_posix())
    if len(pending_paths) >= 64:
        from concurrent.futures import ThreadPoolExecutor
        workers = min(8, max(2, os.cpu_count() or 4))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for rel, meta in pool.map(_hash_one, pending_paths):
                files[rel] = meta
                total_bytes += meta['size']
                if heartbeat is not None:
                    heartbeat()
    else:
        for path in pending_paths:
            rel, meta = _hash_one(path)
            files[rel] = meta
            total_bytes += meta['size']
            if heartbeat is not None:
                heartbeat()
    return files, total_bytes


def copy_project(source, destination, *, progress=None):
    raw_source = Path(source).expanduser()
    if _path_has_link_component(raw_source):
        raise ValueError('Kaynak yolu sembolik bağlantı veya junction içeremez')
    source = resolve_existing(raw_source)
    raw_destination = Path(destination).expanduser()
    if _path_has_link_component(raw_destination):
        raise ValueError('Hedef yolu sembolik bağlantı veya junction içeremez')
    destination = raw_destination.resolve()
    if not source.is_dir() or source == destination or source in destination.parents or destination in source.parents:
        raise ValueError('Kaynak/hedef klasörleri ayrı olmalıdır; iç içe veya aynı klasör kullanılamaz')
    next_update = 0
    phase = ''

    def report():
        nonlocal next_update
        now = time.monotonic()
        if progress is not None and now >= next_update:
            progress(phase)
            next_update = now + 0.75

    def begin(message):
        nonlocal phase, next_update
        phase = message
        next_update = 0
        report()

    begin('Kaynak dosyalarının SHA-256 değerleri hesaplanıyor.')
    before, total_bytes = _file_manifest(source, heartbeat=report if progress else None)
    copied_bytes = 0
    copied_files = 0
    next_copy_update = 0.0
    if destination.exists():
        raise ValueError('Çalışma klasörü zaten var; mevcut dosyalar korunuyor')
    def ignored(directory, names):
        relative = Path(directory).relative_to(source)
        selected = set(before)
        ignored_names = set()
        for name in names:
            candidate = (relative / name).as_posix()
            if name.casefold() == 'target' and (Path(directory) / 'Cargo.toml').is_file():
                ignored_names.add(name)
            elif _is_excluded(name) and candidate not in selected and not any(
                    f.startswith(candidate + '/') for f in selected):
                ignored_names.add(name)
            # Inside a retained but otherwise excluded directory, only the
            # explicitly selected package path is copied.
            elif relative.parts and relative.parts[0].casefold() in EXCLUDED_NAMES:
                if candidate not in selected and not any(f.startswith(candidate + '/') for f in selected):
                    ignored_names.add(name)
        return ignored_names
    try:
        def copy_file(src, dst):
            nonlocal copied_bytes, copied_files, next_copy_update
            report()
            result = shutil.copy2(src, dst)
            copied_bytes += Path(dst).stat().st_size
            copied_files += 1
            # Keep the on-screen journal responsive without one JSON line per
            # file. Always report the final count, even for very short copies.
            now = time.monotonic()
            if progress and (copied_files == len(before) or now >= next_copy_update):
                event = dict(phase='source-copy', completed=copied_bytes, total=total_bytes,
                             unit='bytes', files_completed=copied_files, files_total=len(before))
                progress('PACKAGING_PROGRESS=' + json.dumps(event))
                next_copy_update = now + 0.2
            return result

        begin(f'{len(before)} kaynak dosyası çalışma klasörüne kopyalanıyor.')
        shutil.copytree(source, destination, ignore=ignored, symlinks=True,
                        copy_function=copy_file)
        begin('Kopyalama sırasında özgün kaynağın değişmediği kontrol ediliyor.')
        after_source, _ = _file_manifest(source, heartbeat=report if progress else None)
        begin('Çalışma kopyasının SHA-256 değerleri doğrulanıyor.')
        copied, _ = _file_manifest(destination, heartbeat=report if progress else None)
        if before != after_source:
            raise ValueError('Özgün kaynak kopyalama sırasında değişti; yeniden deneyin')
        if before != copied:
            raise ValueError('Geçici kaynak kopyasının SHA-256 doğrulaması başarısız')
    except Exception:
        if destination.exists() and not _is_link_or_junction(destination):
            shutil.rmtree(destination)
        raise
    print(f'Yerel kaynak çalışma kopyasına alındı: {destination}')
    return destination


def _source_fingerprint(files):
    payload = json.dumps(files, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()


def local_receipt_path(project_root):
    project_root = Path(project_root).expanduser().absolute()
    return project_root.with_name(project_root.name + '.local-source.json')


def _git_evidence(root):
    marker = Path(root) / '.git'
    if not marker.exists() or _is_link_or_junction(marker):
        return {'commit_sha': None, 'commit_verified': False}
    try:
        result = subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'],
                                capture_output=True, text=True, timeout=10, check=False)
        commit = result.stdout.strip().lower()
        if result.returncode or not re.fullmatch(r'[0-9a-f]{40}', commit):
            return {'commit_sha': None, 'commit_verified': False}
        status = subprocess.run(['git', '-C', str(root), 'status', '--porcelain', '--untracked-files=all'],
                                capture_output=True, text=True, timeout=15, check=False)
        clean = status.returncode == 0 and not status.stdout.strip()
        return {'commit_sha': commit if clean else None, 'commit_verified': clean}
    except (OSError, subprocess.SubprocessError):
        return {'commit_sha': None, 'commit_verified': False}


def prepare_project(source, destination, app, entrypoint):
    """Recognize, copy and fingerprint a project without modifying its source."""
    analysis = inspect_project(entrypoint, app)
    source_root = resolve_existing(analysis['project_root'])
    destination = copy_project(source_root, destination)
    copied_entry = destination / analysis['entrypoint']
    receipt_file = local_receipt_path(destination)
    receipt_written = False
    try:
        copied_analysis = inspect_project(copied_entry, app)
        files, total_bytes = _file_manifest(destination)
        source_files, _ = _file_manifest(source_root)
        digest = _source_fingerprint(files)
        if digest != _source_fingerprint(source_files):
            raise ValueError('Kaynak kopyası doğrulanamadı; özgün proje değişmiş olabilir')
        if copied_analysis['application_identity'] != analysis['application_identity']:
            raise ValueError('Kopyalanan proje kimliği doğrulanamadı')
        test_recipe = analysis['test_recipe']
        test_summary = ({'mode': test_recipe.get('mode'),
                         'commands': test_recipe.get('commands', []),
                         'fingerprint_count': len(test_recipe.get('fingerprints', {}))}
                        if isinstance(test_recipe, dict) else None)
        receipt = {
            'schema': 1,
            'source_type': 'local',
            'app': app,
            'application_name': analysis['application_name'],
            'application_identity': analysis['application_identity'],
            'project_root': str(destination.resolve()),
            'entrypoint': analysis['entrypoint'],
            'version': analysis['version'],
            'technology': analysis['technology'],
            'packaging_configuration': analysis['packaging_configuration'],
            'dependencies': analysis['dependencies'],
            'test_recipe': test_summary,
            'test_problem': analysis['test_problem'],
            'profile_build_supported': analysis['profile_build_supported'],
            'source_sha256': digest,
            'source_file_count': len(files),
            'source_bytes': total_bytes,
            **_git_evidence(source_root),
        }
        if receipt_file.exists() or _is_link_or_junction(receipt_file):
            raise ValueError('Yönetilen kaynak doğrulama kaydı zaten var')
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=receipt_file.parent,
                                             prefix='.local-source-', suffix='.tmp', delete=False) as stream:
                temporary = stream.name
                json.dump(receipt, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, receipt_file)
            receipt_written = True
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
        verify_prepared_project(destination, app)
    except Exception:
        if receipt_written and receipt_file.exists() and not _is_link_or_junction(receipt_file):
            receipt_file.unlink()
        if destination.exists() and not _is_link_or_junction(destination):
            shutil.rmtree(destination)
        raise
    summary = {key: receipt[key] for key in (
        'source_type', 'app', 'application_name', 'project_root', 'entrypoint',
        'version', 'technology', 'source_sha256', 'commit_sha', 'commit_verified')}
    print('LOCAL_SOURCE_RECEIPT=' + json.dumps(summary, ensure_ascii=True, separators=(',', ':')))
    return receipt


def verify_prepared_project(project_root, app=None):
    """Recompute the managed copy fingerprint before passing it to later stages."""
    raw_root = Path(project_root).expanduser()
    if _path_has_link_component(raw_root):
        raise ValueError('Yönetilen kaynak yolu bağlantı olamaz')
    root = resolve_existing(raw_root)
    receipt_file = local_receipt_path(root)
    if _is_link_or_junction(receipt_file) or not receipt_file.is_file():
        raise ValueError('Doğrulanmış yerel kaynak kaydı bulunamadı')
    try:
        receipt = json.loads(receipt_file.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('Yerel kaynak doğrulama kaydı okunamadı') from exc
    if (not isinstance(receipt, dict) or receipt.get('schema') != 1
            or receipt.get('source_type') != 'local'
            or (app is not None and receipt.get('app') != app)
            or Path(receipt.get('project_root', '')).resolve() != root):
        raise ValueError('Yerel kaynak kimliği veya yolu doğrulama kaydıyla uyuşmuyor')
    entry = root / receipt.get('entrypoint', '')
    if not entry.is_file() or entry.is_symlink() or not entry.resolve().is_relative_to(root):
        raise ValueError('Kopyalanan proje giriş dosyası eksik veya kaynak dışında')
    files, total_bytes = _file_manifest(root)
    if (_source_fingerprint(files) != receipt.get('source_sha256')
            or len(files) != receipt.get('source_file_count')
            or total_bytes != receipt.get('source_bytes')):
        raise ValueError('Yönetilen yerel kaynak değişti; sonraki aşama başlatılmadı')
    commit = receipt.get('commit_sha')
    if receipt.get('commit_verified') and (not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit)):
        raise ValueError('Yerel Git commit doğrulama kaydı geçersiz')
    if not receipt.get('commit_verified') and commit is not None:
        raise ValueError('Doğrulanmamış yerel commit SHA kaynak kanıtı olarak kabul edilemez')
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--destination', required=True)
    parser.add_argument('--app', choices=sorted(APPLICATIONS.values()))
    parser.add_argument('--entrypoint')
    args = parser.parse_args()
    if args.app and args.entrypoint:
        prepare_project(args.source, args.destination, args.app, args.entrypoint)
    elif args.app or args.entrypoint:
        parser.error('--app ve --entrypoint birlikte verilmelidir')
    else:
        copy_project(args.source, args.destination)


if __name__ == '__main__':
    main()
