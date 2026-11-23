"""Explicit offline generator for resource-only, Ed25519-signed PackPilot deltas.

This prepares *optional* assets for the existing common GitHub draft pipeline.
It never publishes, installs or edits the running application. The inputs must
be actual unpacked installed layouts, NOT Python source repositories.
"""
import hashlib
import filecmp
import io
import json
import re
import zipfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from delta_release import delta_names
from delta_transaction import _validate_scope
from delta_update import (MAX_DELTA_BYTES, MAX_FILE_BYTES, MAX_FILE_COUNT,
                          MAX_MANIFEST_BYTES, safe_relative_path,
                          stage_verified_delta, verify_delta_manifest)
from secure_update import load_policy, no_links, version_tuple

EXTENSIONS = {'.txt', '.json', '.css', '.svg', '.png', '.jpg', '.jpeg', '.ico', '.qm', '.qss', '.webp'}
ROOTS = ('resources', 'translations', 'themes')


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _entries(root):
    """Enumerate only already-external files; reject links and unsafe names."""
    found = {}
    folded = set()
    for directory in ROOTS:
        parent = root / directory
        if not parent.exists() and not parent.is_symlink():
            continue
        no_links(parent)
        if not parent.is_dir():
            raise ValueError('Hızlı güncelleme kaynak dizini geçersiz')
        for path in parent.rglob('*'):
            no_links(path)
            if path.is_dir():
                continue
            if not path.is_file():
                raise ValueError('Hızlı güncelleme kaynak girdisi dosya değil')
            relative = path.relative_to(root).as_posix()
            safe_relative_path(relative)
            key = relative.casefold()
            if key in folded:
                raise ValueError('Hızlı güncelleme dosya yolları çakışıyor')
            folded.add(key)
            if path.suffix.lower() not in EXTENSIONS:
                # Unknown files in resource folders are explicitly excluded,
                # never copied into executable installation paths.
                continue
            if path.stat().st_size > MAX_FILE_BYTES:
                raise ValueError('Hızlı güncelleme dosyası boyut sınırını aştı')
            found[relative] = path
    return found


def _inventory(root):
    """Enumerate entire installed layout to detect ANY unsupported change."""
    found = {}
    folded = set()
    for file in root.rglob('*'):
        no_links(file)
        if file.is_dir():
            continue
        if not file.is_file():
            raise ValueError('Kurulu sürüm karşılaştırmasında bilinmeyen dosya türü')
        name = safe_relative_path(file.relative_to(root).as_posix())
        folded_name = name.casefold()
        if folded_name in folded:
            raise ValueError('Kurulu dosya adlarında büyük/küçük harf çakışması')
        folded.add(folded_name)
        found[name] = file
    return found


def _check_entire_layout(base, target):
    """Do not mislabel a resource-only patch as a full-version code update."""
    old, new = _inventory(base), _inventory(target)
    if set(old) != set(new):
        raise ValueError('Kurulu sürümlerde dosya ekleme/silme var; tam Setup gerekli')
    allowed = set()
    for name in old:
        parts = name.split('/')
        if len(parts) >= 2 and parts[0] in ROOTS and Path(name).suffix.lower() in EXTENSIONS:
            allowed.add(name)
            continue
        if not filecmp.cmp(old[name], new[name], shallow=False):
            raise ValueError('Çalıştırılabilir/kod veya desteklenmeyen dosya değişti; tam Setup gerekli: ' + name)
    return allowed


def _signing_key(path, trusted_key):
    p = no_links(path)
    if not p.is_file() or p.stat().st_size > 16 * 1024:
        raise ValueError('Ed25519 özel anahtar dosyası geçersiz')
    try:
        private = serialization.load_pem_private_key(p.read_bytes(), password=None)
    except (ValueError, TypeError) as exc:
        raise ValueError('PEM Ed25519 özel anahtar okunamadı') from exc
    if not isinstance(private, Ed25519PrivateKey):
        raise ValueError('Ed25519 özel anahtar gerekli')
    pub = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    expected = trusted_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if pub != expected:
        raise ValueError('Özel anahtar kurulumun güvenilir Ed25519 anahtarıyla eşleşmiyor')
    return private


def build_resource_delta(base_root, target_root, policy_path, base_version, version, signing_key,
                         output_dir):
    """Return (ZIP, signed-manifest, signature) paths, to pass as `additional`.

    No assets are created unless at least one existing allowed external file
    changed. New/deleted files and executable changes are not patchable here;
    call sites must retain the full Setup as the primary update artifact.
    """
    policy, public = load_policy(policy_path)
    if policy['app'] != 'PackPilot':
        raise ValueError('Delta üretimi yalnız PackPilot için etkin')
    version_tuple(base_version)
    if version_tuple(version) <= version_tuple(base_version):
        raise ValueError('Hedef sürüm başlangıçtan yeni olmalı')
    base, target, output = map(no_links, (base_root, target_root, output_dir))
    if not base.is_dir() or not target.is_dir() or not output.is_dir():
        raise ValueError('Delta klasörleri önceden mevcut olmalı')
    if (len({base, target, output}) != 3 or any(a in b.parents for a in (base, target, output)
                                               for b in (base, target, output) if a != b)):
        raise ValueError('Delta giriş ve çıkış klasörleri birbirinden ayrı olmalı')
    private = _signing_key(signing_key, public)
    allowed = _check_entire_layout(base, target)
    old, new = _entries(base), _entries(target)
    added_or_deleted = set(old) ^ set(new)
    if added_or_deleted:
        raise ValueError('Eklenen/silinen kaynak dosyası hızlı güncelleme ile desteklenmiyor: '
                         + sorted(added_or_deleted)[0])
    entries = []
    content = {}
    for relative in sorted(old):
        before = old[relative].read_bytes()
        after = new[relative].read_bytes()
        if before == after:
            continue
        content[relative] = after
        entries.append({'path': relative, 'old_sha256': _digest(before),
                        'new_sha256': _digest(after), 'size': len(after)})
    if not entries:
        raise ValueError('Hızlı güncellemeye uygun değişen dosya yok')
    if len(entries) > MAX_FILE_COUNT:
        raise ValueError('Hızlı güncelleme dosya sayısı sınırını aştı')
    _validate_scope({'files': entries})
    archive_stream = io.BytesIO()
    with zipfile.ZipFile(archive_stream, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(content):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content[name])
    zip_data = archive_stream.getvalue()
    if len(zip_data) > MAX_DELTA_BYTES:
        raise ValueError('Delta ZIP boyut sınırını aştı')
    archive_name = f'PackPilot-{version}-delta.zip'
    manifest_name, signature_name = delta_names(policy['app'], version)
    doc = {'schema': 1, 'kind': 'delta', 'app': policy['app'], 'base_version': base_version,
           'version': version, 'tag': f"{policy['app']}-v{version}",
           'archive_name': archive_name, 'archive_size': len(zip_data),
           'archive_sha256': _digest(zip_data), 'files': entries}
    raw = (json.dumps(doc, ensure_ascii=True, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError('Delta manifest boyutu sınırı aştı')
    signature = private.sign(raw)
    verified = verify_delta_manifest(raw, signature, policy_path, base_version)
    # Full self-check before making assets visible to the publication pipeline.
    import tempfile
    with tempfile.TemporaryDirectory(prefix='packpilot-delta-selfcheck-') as work:
        stage_verified_delta(zip_data, verified, work)
    paths = (output / archive_name, output / manifest_name, output / signature_name)
    if any(p.exists() or p.is_symlink() for p in paths):
        raise ValueError('Delta çıktı dosyaları zaten var; üzerine yazma engellendi')
    try:
        for path, data in zip(paths, (zip_data, raw, signature)):
            with path.open('xb') as stream:
                stream.write(data)
        return paths
    except BaseException:
        for path in paths:
            path.unlink(missing_ok=True)
        raise
