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
from pathlib import Path
import re
import stat
import sys
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

SCHEMA = 1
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


def _valid_modules(files):
    if not isinstance(files, dict) or not 1 <= len(files) <= MAX_FILES:
        raise ValueError('Kod paketi dosya listesi geçersiz')
    seen = set()
    for name, digest in files.items():
        if not isinstance(name, str) or not MODULE.fullmatch(name) or name in EXCLUDED:
            raise ValueError('Kod paketi yolu geçersiz')
        if name.casefold() in seen or not isinstance(digest, str) or not SHA.fullmatch(digest):
            raise ValueError('Kod paketi dosya özeti veya adı geçersiz')
        seen.add(name.casefold())
    if 'main.py' not in files:
        raise ValueError('Kod paketinde main.py bulunmalı')


def _inventory(zipped, files):
    with zipfile.ZipFile(io.BytesIO(zipped)) as archive:
        entries = archive.infolist()
        if len(entries) != len(files) or {x.filename for x in entries} != set(files):
            raise ValueError('Kod ZIP dosya listesiyle eşleşmiyor')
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
            found[entry.filename.removesuffix('.py')] = blob
        return found


def verify_code_overlay(root, policy_path, *, min_version=None):
    """Validate entire external code snapshot. Never fall back on bad signatures."""
    from secure_update import load_policy, no_links, version_tuple
    root = no_links(Path(root))
    directory = root.joinpath(*OVERLAY_PARTS)
    if not directory.exists() and not directory.is_symlink():
        return None
    no_links(directory)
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
    if not isinstance(doc, dict) or set(doc) != expected or type(doc['schema']) is not int or doc['schema'] != SCHEMA or doc['kind'] != 'python-code':
        raise ValueError('Kod güncelleme manifest şeması geçersiz')
    if doc['app'] != policy['app'] or not isinstance(doc['version'], str) or not isinstance(doc['runtime_base'], str):
        raise ValueError('Kod güncelleme uygulama/sürüm kimliği geçersiz')
    version_tuple(doc['version'])
    version_tuple(doc['runtime_base'])
    if min_version is not None and (doc['runtime_base'] != min_version or version_tuple(doc['version']) <= version_tuple(min_version)):
        raise ValueError('Kod güncellemesi mevcut sabit başlatıcı sürümüyle uyumsuz')
    if (type(doc['archive_size']) is not int or doc['archive_size'] != len(archive)
            or not SHA.fullmatch(str(doc['archive_sha256'])) or _sha(archive) != doc['archive_sha256']):
        raise ValueError('Kod güncelleme ZIP SHA-256 doğrulaması başarısız')
    _valid_modules(doc['files'])
    return doc, _inventory(archive, doc['files'])


class _CodeLoader(importlib.abc.Loader):
    def __init__(self, name, source, root):
        self.name, self.source, self.root = name, source, root

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        filename = str(self.root / (self.name + '.py'))
        module.__file__ = filename
        exec(compile(self.source, filename, 'exec'), module.__dict__)


class _CodeFinder(importlib.abc.MetaPathFinder):
    def __init__(self, sources, root):
        self.sources, self.root = sources, Path(root)

    def find_spec(self, fullname, path=None, target=None):
        if path is not None or fullname not in self.sources:
            return None
        return importlib.machinery.ModuleSpec(fullname, _CodeLoader(fullname, self.sources[fullname], self.root),
                                             origin=str(self.root / (fullname + '.py')))


def install_code_overlay(root, policy_path, *, min_version=None):
    verified = verify_code_overlay(root, policy_path, min_version=min_version)
    if verified is None:
        return None
    doc, sources = verified
    if any(name in sys.modules for name in sources):
        raise ValueError('Kod güncellemesi çok geç yüklendi; uygulama modülleri zaten içe aktarılmış')
    if any(isinstance(f, _CodeFinder) for f in sys.meta_path):
        raise ValueError('Kod güncellemesi zaten etkin')
    finder = _CodeFinder(sources, root)
    sys.meta_path.insert(0, finder)
    return doc['version']


def create_code_archive(source, output, policy_path, signing_key, *, runtime_base, version):
    """Offline publisher: emit complete signed code snapshot, never publish/install."""
    from secure_update import load_policy, no_links, version_tuple
    source, output = no_links(Path(source)), no_links(Path(output))
    policy, public = load_policy(policy_path)
    if version_tuple(version) <= version_tuple(runtime_base):
        raise ValueError('Hedef sürüm sabit başlatıcı sürümünden yeni olmalı')
    blobs = {}
    for file in sorted(source.glob('*.py')):
        no_links(file)
        if file.name in EXCLUDED or file.name.startswith('test_'):
            continue
        if not MODULE.fullmatch(file.name) or file.stat().st_size > MAX_FILE:
            raise ValueError('Kod dosyası veya boyutu geçersiz')
        blobs[file.name] = file.read_bytes()
        compile(blobs[file.name], file.name, 'exec')
    if any(name in EXCLUDED for name in blobs):
        raise ValueError('Sabit yükleyici kod paketine alınamaz')
    _valid_modules({name: _sha(blob) for name, blob in blobs.items()})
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
    doc = {'schema': SCHEMA, 'kind': 'python-code', 'app': policy['app'], 'version': version,
           'runtime_base': runtime_base, 'archive_sha256': _sha(archive),
           'archive_size': len(archive), 'files': {name: _sha(blob) for name, blob in sorted(blobs.items())}}
    raw = (json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n').encode()
    if not output.exists():
        output.mkdir(parents=True)
    no_links(output)
    if any((output / name).exists() or (output / name).is_symlink() for name in ('manifest.json', 'manifest.sig', 'code.zip')):
        raise ValueError('Kod paketinin üzerine yazma yasak')
    (output / 'code.zip').write_bytes(archive)
    (output / 'manifest.json').write_bytes(raw)
    (output / 'manifest.sig').write_bytes(private.sign(raw))
    return doc
