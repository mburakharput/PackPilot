"""Build a *signed but not automatically installable* delta for an opted-in app.

Every input is a real unpacked installation layout, not a source tree. The
installed updater capability must be pinned and publisher-signed. Installation
is only possible after consumer-side support for this manifest schema ships.
"""
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from delivery_evidence import trusted_capability, compare_installed_layouts, _read_small
from delta_update import MAX_DELTA_BYTES, MAX_MANIFEST_BYTES
from secure_update import no_links


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _signed(private_key, public_key, raw):
    private = serialization.load_pem_private_key(_read_small(private_key, 16384), password=None)
    if not isinstance(private, Ed25519PrivateKey):
        raise ValueError('Ed25519 özel anahtarı gerekli')
    trusted = serialization.load_pem_public_key(_read_small(public_key, 8192))
    private_public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    trust_public = trusted.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if private_public != trust_public:
        raise ValueError('İmza anahtarı kayıtlı uygulama anahtarıyla eşleşmiyor')
    signature = private.sign(raw)
    trusted.verify(signature, raw)
    return signature


def build_signed_delivery_delta(*, app_id, base_version, target_version, old_root,
                                new_root, installed_updater, capability_raw,
                                capability_signature, pinned_public_key,
                                signing_private_key, output_dir):
    """Build ZIP, JSON, .sig; no installer side effects and no GitHub calls."""
    capability = trusted_capability(capability_raw, capability_signature, pinned_public_key,
                                    app_id=app_id, base_version=base_version,
                                    target_version=target_version)
    old, new, out = (no_links(p) for p in (old_root, new_root, output_dir))
    if not out.is_dir() or old == new or out in old.parents or out in new.parents or old in out.parents or new in out.parents:
        raise ValueError('Kurulum görüntüleri ve çıktı klasörü ayrı ve mevcut olmalı')
    changes = compare_installed_layouts(old, new, capability, installed_updater=installed_updater)
    # App ID comes from the signed capability, not a user-entered file name.
    stem = f'{app_id}-{target_version}-delta'
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', stem):
        raise ValueError('Delta dosya adı geçersiz')
    paths = tuple(out / (stem + suffix) for suffix in ('.zip', '.json', '.json.sig'))
    if any(path.exists() or path.is_symlink() for path in paths):
        raise ValueError('Çıktı dosyaları zaten var; üzerine yazılmayacak')
    archive_buffer = io.BytesIO()
    with zipfile.ZipFile(archive_buffer, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for entry in changes:
            name = entry['path']
            payload = (new / name).read_bytes()
            if len(payload) != entry['size'] or _digest(payload) != entry['new_sha256']:
                raise ValueError('Hedef dosya karşılaştırma sonrasında değişti')
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            zf.writestr(info, payload)
    archive = archive_buffer.getvalue()
    if len(archive) > MAX_DELTA_BYTES:
        raise ValueError('Delta ZIP boyut sınırı aştı')
    manifest = {'schema': 2, 'kind': 'delivery-delta', 'app_id': app_id,
                'base_version': base_version, 'version': target_version,
                'updater_sha256': capability['updater_sha256'],
                'capability_sha256': _digest(capability_raw),
                'archive_name': paths[0].name, 'archive_size': len(archive),
                'archive_sha256': _digest(archive), 'files': changes}
    raw = (json.dumps(manifest, sort_keys=True, ensure_ascii=True, separators=(',', ':')) + '\n').encode('ascii')
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError('Delta manifesti boyut sınırı aştı')
    signature = _signed(signing_private_key, pinned_public_key, raw)
    # Verify ZIP inventory before writing anything to the release area.
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        if zf.namelist() != [entry['path'] for entry in changes]:
            raise ValueError('Delta ZIP dosya listesi uyuşmuyor')
        for entry in changes:
            if _digest(zf.read(entry['path'])) != entry['new_sha256']:
                raise ValueError('Delta ZIP özeti uyuşmuyor')
    written = []
    try:
        for path, data in zip(paths, (archive, raw, signature)):
            with path.open('xb') as stream:
                stream.write(data)
            written.append(path)
    except BaseException:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    return paths


def verify_signed_delivery_delta(archive, raw, signature, pinned_public_key, *, app_id,
                                 base_version, target_version, installed_updater):
    """Independent publish-time verifier. This does not install the delta."""
    import cryptography.exceptions
    key = serialization.load_pem_public_key(_read_small(pinned_public_key, 8192))
    try:
        key.verify(signature, raw)
    except cryptography.exceptions.InvalidSignature as exc:
        raise ValueError('Delta manifest imzası geçersiz') from exc
    if len(raw) > MAX_MANIFEST_BYTES or not isinstance(signature, bytes) or len(signature) != 64:
        raise ValueError('Delta manifest boyutu veya imza uzunluğu geçersiz')
    manifest = json.loads(raw)
    required = {'schema','kind','app_id','base_version','version','updater_sha256',
                'capability_sha256','archive_name','archive_size','archive_sha256','files'}
    if (not isinstance(manifest, dict) or set(manifest) != required or manifest['schema'] != 2
            or manifest['kind'] != 'delivery-delta' or manifest['app_id'] != app_id
            or manifest['base_version'] != base_version or manifest['version'] != target_version):
        raise ValueError('Delta yayın kimliği uyuşmuyor')
    installed = no_links(installed_updater)
    if not installed.is_file() or _digest(installed.read_bytes()) != manifest['updater_sha256']:
        raise ValueError('Kurulu güncelleyici uyuşmuyor')
    if not isinstance(archive, bytes) or len(archive) != manifest['archive_size'] or _digest(archive) != manifest['archive_sha256']:
        raise ValueError('Delta ZIP özeti uyuşmuyor')
    if not isinstance(manifest['files'], list) or not manifest['files']:
        raise ValueError('Delta dosya listesi boş')
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        if zf.namelist() != [item['path'] for item in manifest['files']]:
            raise ValueError('Delta ZIP dosya listesi uyuşmuyor')
        for item in manifest['files']:
            if _digest(zf.read(item['path'])) != item['new_sha256'] or len(zf.read(item['path'])) != item['size']:
                raise ValueError('Delta dosya özeti uyuşmuyor')
    return manifest
