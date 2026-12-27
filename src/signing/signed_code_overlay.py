"""PackPilot signed code overlay: an optional, versioned pure-Python code layer.

Frozen bootstrap remains immutable. An overlay is selected only after complete
Ed25519, SHA-256, archive-inventory and Windows-path validation. The import hook
precedes PyInstaller's frozen importer; __file__ keeps the installed resource root.
No installation or network operation is performed here.
"""
import hashlib
import importlib.abc
import importlib.machinery
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

SCHEMA = 1
PACKAGE_SCHEMA = 2
# Never offer a schema-2 snapshot to the existing flat 1.3.24 Setup.
# A new full Setup with this bootstrap is required before enabling it.
PACKAGE_MIN_RUNTIME = '1.3.25'
PACKAGE_ROOTS = ('packpilot_core', 'src')
MAX_EXPANDED = 64 * 1024 * 1024
MAX_ARCHIVE = 32 * 1024 * 1024
MAX_FILES = 1200
MAX_FILE = 2 * 1024 * 1024
SHA = re.compile(r'[a-f0-9]{64}\Z')
MODULE = re.compile(r'[a-zA-Z_][a-zA-Z0-9_]*\.py\Z')
OVERLAY_PARTS = ('code-updates', 'active')
# These modules form the permanently frozen trust/bootstrap boundary.
# They cannot be replaced by a mutable signed code snapshot.
EXCLUDED = {'signed_code_overlay.py', 'frozen_bootstrap.py',
            'secure_update.py', 'release_center_profiles.py',
            'release_repository_identity.py'}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _module_name(name):
    if name.endswith('/__init__.py'):
        return name[:-len('/__init__.py')].replace('/', '.')
    return name.removesuffix('.py').replace('/', '.')


def _valid_code_path(name, schema, *, source_tree=False):
    if not isinstance(name, str) or len(name) > 240:
        return False
    parts = name.split('/')
    if not MODULE.fullmatch(parts[-1]):
        return False
    # Windows device names and immutable bootstrap names must not be aliased.
    reserved = {'con', 'prn', 'aux', 'nul', *(f'com{i}' for i in range(1, 10)),
                *(f'lpt{i}' for i in range(1, 10))}
    if any(part.split('.')[0].casefold() in reserved for part in parts):
        return False
    if not source_tree and parts[-1].casefold() in EXCLUDED:
        return False
    if len(parts) == 1:
        return (name.casefold() not in {item.casefold() for item in EXCLUDED}
                and name[:-3].casefold() not in PACKAGE_ROOTS)
    return (schema == PACKAGE_SCHEMA and parts[0] in PACKAGE_ROOTS
            and len(parts) <= 8
            and all(re.fullmatch(r'[a-zA-Z_][a-zA-Z0-9_]*', part) and part != '__pycache__'
                    for part in parts[:-1]))


def _valid_modules(files, schema=SCHEMA, *, source_tree=False):
    if not isinstance(files, dict) or not 1 <= len(files) <= MAX_FILES:
        raise ValueError('Kod paketi dosya listesi geçersiz')
    seen, modules, directories = set(), set(), {}
    for name, digest in files.items():
        if not _valid_code_path(name, schema, source_tree=source_tree):
            raise ValueError('Kod paketi yolu geçersiz')
        module = _module_name(name).casefold()
        if (name.casefold() in seen or module in modules
                or not isinstance(digest, str) or not SHA.fullmatch(digest)):
            raise ValueError('Kod paketi dosya özeti veya adı geçersiz')
        seen.add(name.casefold())
        modules.add(module)
        parts = name.split('/')
        for index in range(1, len(parts)):
            directory = '/'.join(parts[:index])
            previous = directories.setdefault(directory.casefold(), directory)
            if previous != directory or directory + '/__init__.py' not in files:
                raise ValueError('Kod paketi dizini belirsiz veya __init__.py eksik')
    if 'main.py' not in files:
        raise ValueError('Kod paketinde main.py bulunmalı')
    if schema == PACKAGE_SCHEMA and not directories:
        raise ValueError('Şema 2 için paket dizini gerekli')


def package_python_files(source):
    """Inventory only explicitly owned regular Python packages, without imports.

    Shared by the publisher, source ZIP and frozen runtime builder. Unknown
    package roots are not silently promoted into the signed code namespace.
    """
    from secure_update import no_links
    source = no_links(Path(source))
    found = []
    for item in source.iterdir():
        if item.name.casefold() in {name + '.py' for name in PACKAGE_ROOTS}:
            raise ValueError('Ayrılmış Python paket adı kök modülüyle çakışıyor')
        if item.name.casefold() in PACKAGE_ROOTS and item.name not in PACKAGE_ROOTS:
            raise ValueError('Paket kökü harf büyüklüğü geçersiz')
    def walk_error(exc):
        raise exc

    for name in PACKAGE_ROOTS:
        root = no_links(source / name)
        if not root.exists():
            continue
        if not root.is_dir():
            raise ValueError('Python paket kökü klasör olmalı')
        for current, dirs, files in os.walk(root, followlinks=False, onerror=walk_error):
            folder = no_links(Path(current))
            for directory in dirs[:]:
                child = no_links(folder / directory)
                if not child.is_dir():
                    raise ValueError('Python paket dizini geçersiz')
                if directory == '__pycache__':
                    dirs.remove(directory)
            # Non-Python resources may live under a package root (for example
            # JSON schemas). They are distributed as ordinary source assets,
            # but must not enter the signed Python-code overlay.
            python_files = [filename for filename in files if filename.lower().endswith('.py')]
            if not python_files:
                continue
            if '__init__.py' not in python_files:
                raise ValueError('Python paketinde __init__.py eksik')
            for filename in sorted(python_files):
                file = no_links(folder / filename)
                relative = file.relative_to(source).as_posix()
                if not _valid_code_path(relative, PACKAGE_SCHEMA, source_tree=True) or not file.is_file():
                    raise ValueError('Python paket dosyası geçersiz: ' + relative)
                found.append(file)
    if found:
        # Reuse the manifest's collision and hierarchy rules before copying.
        _valid_modules({'main.py': '0' * 64, **{
            path.relative_to(source).as_posix(): '0' * 64 for path in found}}, PACKAGE_SCHEMA, source_tree=True)
    return tuple(sorted(found))


def _inventory(zipped, files):
    with zipfile.ZipFile(io.BytesIO(zipped)) as archive:
        entries = archive.infolist()
        if len(entries) != len(files) or {x.filename for x in entries} != set(files):
            raise ValueError('Kod ZIP dosya listesiyle eşleşmiyor')
        if sum(entry.file_size for entry in entries) > MAX_EXPANDED:
            raise ValueError('Kod ZIP açılmış boyut sınırı aşıldı')
        found = {}
        for entry in entries:
            mode = stat.S_IFMT(entry.external_attr >> 16)
            if (entry.filename not in files or mode not in (0, stat.S_IFREG)
                    or entry.flag_bits & 1 or entry.file_size > MAX_FILE):
                raise ValueError('Kod ZIP girdisi güvenli değil')
            blob = archive.read(entry)
            if _sha(blob) != files[entry.filename]:
                raise ValueError('Kod ZIP dosya özeti uyuşmuyor')
            try:
                compile(blob, entry.filename, 'exec')
            except (SyntaxError, ValueError) as exc:
                raise ValueError('Kod ZIP Python derlemesi geçersiz') from exc
            found[_module_name(entry.filename)] = blob
        return found


def verify_code_overlay(root, policy_path, *, min_version=None):
    """Validate entire external code snapshot. Never fall back on bad signatures."""
    from secure_update import no_links
    root = no_links(Path(root))
    directory = root.joinpath(*OVERLAY_PARTS)
    if not directory.exists() and not directory.is_symlink() and not directory.is_junction():
        return None
    return verify_code_directory(directory, policy_path, min_version=min_version)


def verify_code_directory(directory, policy_path, *, min_version=None):
    """Verify the same signed snapshot format in an arbitrary output folder."""
    from secure_update import load_policy, no_links, version_tuple
    directory = no_links(Path(directory))
    if not directory.is_dir():
        raise ValueError('Kod güncelleme klasörü geçersiz')
    locations = [directory / name for name in ('manifest.json', 'manifest.sig', 'code.zip')]
    for location in locations:
        no_links(location)
        if not location.is_file():
            raise ValueError('Kod güncelleme paketi eksik')
    if locations[0].stat().st_size > 256 * 1024 or locations[1].stat().st_size != 64 or locations[2].stat().st_size > MAX_ARCHIVE:
        raise ValueError('Kod güncelleme paketi boyut sınırını aşıyor')
    raw, sig, archive = (path.read_bytes() for path in locations)
    policy, key = load_policy(policy_path)
    try:
        key.verify(sig, raw)
    except Exception as exc:
        raise ValueError('Kod güncellemesinin Ed25519 imzası geçersiz') from exc
    try:
        doc = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise ValueError('Kod güncelleme manifesti okunamadı') from exc
    expected = {'schema', 'kind', 'app', 'version', 'runtime_base', 'archive_sha256', 'archive_size', 'files'}
    if not isinstance(doc, dict) or set(doc) != expected or type(doc['schema']) is not int or doc['schema'] not in (SCHEMA, PACKAGE_SCHEMA) or doc['kind'] != 'python-code':
        raise ValueError('Kod güncelleme manifest şeması geçersiz')
    if doc['app'] != policy['app'] or not isinstance(doc['version'], str) or not isinstance(doc['runtime_base'], str):
        raise ValueError('Kod güncelleme uygulama/sürüm kimliği geçersiz')
    version_tuple(doc['version'])
    version_tuple(doc['runtime_base'])
    if (doc['schema'] == PACKAGE_SCHEMA
            and version_tuple(doc['runtime_base']) < version_tuple(PACKAGE_MIN_RUNTIME)):
        raise ValueError('Şema 2 için yeni Setup tabanı gerekli')
    if (version_tuple(doc['version']) <= version_tuple(doc['runtime_base'])
            or (min_version is not None and doc['runtime_base'] != min_version)):
        raise ValueError('Kod güncellemesi mevcut sabit başlatıcı sürümüyle uyumsuz')
    if (type(doc['archive_size']) is not int or doc['archive_size'] != len(archive)
            or not SHA.fullmatch(str(doc['archive_sha256'])) or _sha(archive) != doc['archive_sha256']):
        raise ValueError('Kod güncelleme ZIP SHA-256 doğrulaması başarısız')
    _valid_modules(doc['files'], doc['schema'])
    return doc, _inventory(archive, doc['files'])


class _CodeLoader(importlib.abc.Loader):
    def __init__(self, name, source, root, *, package=False):
        self.name, self.source, self.root = name, source, root
        self.package = package

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        relative = self.name.replace('.', '/')
        relative += '/__init__.py' if self.package else '.py'
        filename = str(self.root / relative)
        module.__file__ = filename
        exec(compile(self.source, filename, 'exec'), module.__dict__)


def _flat_source(sources, name):
    """Resolve legacy top-level imports in the same order as src._paths."""
    for prefix in ('packpilot_core.modules', 'src.ui', 'src.runner', 'src.release',
                   'src.github', 'src.signing', 'src.packaging'):
        key = prefix + '.' + name
        if key in sources:
            return key
    return None


class _CodeFinder(importlib.abc.MetaPathFinder):
    def __init__(self, sources, root, *, packages=()):
        self.sources, self.root = sources, Path(root)
        self.packages = frozenset(packages)
        self.package_roots = frozenset(name.split('.')[0] for name in packages)

    def find_spec(self, fullname, path=None, target=None):
        resolved_name = fullname
        if fullname not in self.sources:
            if path is None and (key := _flat_source(self.sources, fullname)):
                resolved_name = key
            else:
                if fullname.split('.')[0] in self.package_roots:
                    # Do not mix a complete signed package with stale frozen or
                    # on-disk submodules omitted from that signed inventory.
                    raise ModuleNotFoundError(fullname, name=fullname)
                return None
        if path is not None and resolved_name.split('.')[0] not in self.package_roots:
            return None
        package = resolved_name in self.packages
        relative = resolved_name.replace('.', '/') + ('/__init__.py' if package else '.py')
        return importlib.machinery.ModuleSpec(
            fullname, _CodeLoader(resolved_name, self.sources[resolved_name], self.root, package=package),
            origin=str(self.root / relative), is_package=package)


def install_code_overlay(root, policy_path, *, min_version=None):
    verified = verify_code_overlay(root, policy_path, min_version=min_version)
    if verified is None:
        return None
    doc, sources = verified
    packages = {_module_name(name) for name in doc['files'] if name.endswith('/__init__.py')}
    roots = {name.split('.')[0] for name in packages}
    if any(name in sources or name.split('.')[0] in roots for name in sys.modules):
        raise ValueError('Kod güncellemesi çok geç yüklendi; uygulama modülleri zaten içe aktarılmış')
    if any(isinstance(f, _CodeFinder) for f in sys.meta_path):
        raise ValueError('Kod güncellemesi zaten etkin')
    finder = _CodeFinder(sources, root, packages=packages)
    sys.meta_path.insert(0, finder)
    return doc['version']


def verified_child_source(name):
    """Resolve an existing CLI script from the active verified snapshot.

    None means no overlay is active. Missing code in an active snapshot is
    an error, never permission to execute a stale on-disk script instead.
    """
    finders = [finder for finder in sys.meta_path if isinstance(finder, _CodeFinder)]
    if not finders:
        return None
    if len(finders) != 1:
        raise ValueError('İç işlem imzalı kod paketinde bulunamadı')
    finder = finders[0]
    key = name if name in finder.sources else _flat_source(finder.sources, name)
    if key not in finder.sources or key in finder.packages:
        raise ValueError('İç işlem imzalı kod paketinde bulunamadı')
    return finder.sources[key]


def create_code_archive(source, output, policy_path, signing_key, *, runtime_base, version, schema=SCHEMA):
    """Offline publisher: emit complete signed code snapshot, never publish/install."""
    from secure_update import load_policy, no_links, version_tuple
    source, output = no_links(Path(source)), no_links(Path(output))
    policy, public = load_policy(policy_path)
    if version_tuple(version) <= version_tuple(runtime_base):
        raise ValueError('Hedef sürüm sabit başlatıcı sürümünden yeni olmalı')
    if type(schema) is not int or schema not in (SCHEMA, PACKAGE_SCHEMA):
        raise ValueError('Kod paketi şeması geçersiz')
    package_files = package_python_files(source)
    if schema == PACKAGE_SCHEMA and version_tuple(runtime_base) < version_tuple(PACKAGE_MIN_RUNTIME):
        raise ValueError('Şema 2 için yeni Setup tabanı gerekli')
    if package_files and schema != PACKAGE_SCHEMA:
        raise ValueError('Paketli kaynak için yeni Setup tabanı ve açık şema 2 seçimi gerekli')
    blobs = {}
    total = 0
    for file in [*sorted(source.glob('*.py')), *package_files]:
        no_links(file)
        name = file.relative_to(source).as_posix()
        if file.name.casefold() in EXCLUDED or (file.parent == source and file.name.startswith('test_')):
            continue
        if (not _valid_code_path(name, schema) or not file.is_file()
                or file.stat().st_size > MAX_FILE):
            raise ValueError('Kod dosyası veya boyutu geçersiz')
        blobs[name] = file.read_bytes()
        total += len(blobs[name])
        if len(blobs[name]) > MAX_FILE or total > MAX_EXPANDED or len(blobs) > MAX_FILES:
            raise ValueError('Kod dosyası veya paket boyut sınırı aşıldı')
        compile(blobs[name], name, 'exec')
    if sum(map(len, blobs.values())) > MAX_EXPANDED:
        raise ValueError('Kod paketi açılmış boyut sınırı aşıldı')
    _valid_modules({name: _sha(blob) for name, blob in blobs.items()}, schema)
    archive_buffer = io.BytesIO()
    with zipfile.ZipFile(archive_buffer, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zipped:
        for name, blob in sorted(blobs.items()):
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            zipped.writestr(info, blob)
    archive = archive_buffer.getvalue()
    if len(archive) > MAX_ARCHIVE:
        raise ValueError('Kod arşivi boyut sınırı aşıldı')
    no_links(Path(signing_key))
    private = serialization.load_pem_private_key(Path(signing_key).read_bytes(), password=None)
    if not isinstance(private, Ed25519PrivateKey):
        raise ValueError('Ed25519 özel anahtar gerekli')
    pub = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if pub != public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw):
        raise ValueError('İmza anahtarı uygulamanın güvenilir anahtarıyla eşleşmiyor')
    doc = {'schema': schema, 'kind': 'python-code', 'app': policy['app'], 'version': version,
           'runtime_base': runtime_base, 'archive_sha256': _sha(archive),
           'archive_size': len(archive), 'files': {name: _sha(blob) for name, blob in sorted(blobs.items())}}
    raw = (json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n').encode()
    if len(raw) > 256 * 1024:
        raise ValueError('Kod manifesti boyut sınırı aşıldı')
    if not output.exists():
        output.mkdir(parents=True)
    no_links(output)
    if any((output / name).exists() or (output / name).is_symlink() for name in ('manifest.json', 'manifest.sig', 'code.zip')):
        raise ValueError('Kod paketinin üzerine yazma yasak')
    (output / 'code.zip').write_bytes(archive)
    (output / 'manifest.json').write_bytes(raw)
    (output / 'manifest.sig').write_bytes(private.sign(raw))
    return doc
