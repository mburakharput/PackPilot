"""Offline, signed full-file patch *candidate* for PackPilot; NEVER installs.

Executable/Python/DLL payloads may be packaged for Windows acceptance. No trust
anchor can be loaded from the bundle and this API grants no deployment authority.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from secure_update import no_links, version_tuple
from self_update_planner import _inventory
from delta_update import safe_relative_path

_MAX_FILES = 256
_MAX_FILE = 256 * 1024 * 1024
_MAX_ARCHIVE = 512 * 1024 * 1024
_ALLOWED = frozenset({'.exe', '.dll', '.pyd', '.py', '.pyc', '.json', '.txt', '.css',
                      '.svg', '.png', '.jpg', '.jpeg', '.ico', '.qm', '.qss', '.webp'})
_PROTECTED = frozenset({'packpilot-updater.exe', 'unins000.exe', 'unins000.dat'})
_SHA = re.compile(r'[0-9a-f]{64}\Z')


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _canonical(doc: dict) -> bytes:
    return (json.dumps(doc, sort_keys=True, separators=(',', ':'), ensure_ascii=True) + '\n').encode('ascii')


def _validate_versions(base_version: str, target_version: str):
    if not (isinstance(base_version, str) and isinstance(target_version, str)
            and version_tuple(target_version) > version_tuple(base_version)):
        raise ValueError('Hedef sürüm eski sürümden yüksek olmalı')


def _paths(old_root, new_root):
    old, new = no_links(old_root), no_links(new_root)
    if not old.is_dir() or not new.is_dir() or old == new or old in new.parents or new in old.parents:
        raise ValueError('Bağımsız iki güvenli kurulum anlık görüntüsü gerekli')
    return old, new


def _changes(old: Path, new: Path):
    a, b = _inventory(old), _inventory(new)
    if not a or set(a) != set(b):
        raise ValueError('Eklenen/silinen dosyalar için tam Setup gerekli')
    changes = []
    for path in sorted(a):
        if a[path] == b[path]:
            continue
        safe_relative_path(path)
        suffix = Path(path).suffix.lower()
        if suffix not in _ALLOWED or Path(path).name.casefold() in _PROTECTED:
            raise ValueError('Korunan veya desteklenmeyen dosya: ' + path)
        if b[path]['size'] > _MAX_FILE:
            raise ValueError('Dosya yama boyut sınırını aşıyor')
        changes.append({'path': path, 'old_sha256': a[path]['sha256'],
                        'new_sha256': b[path]['sha256'], 'size': b[path]['size']})
    if not changes or len(changes) > _MAX_FILES:
        raise ValueError('Değişiklik yok veya dosya sayısı sınırı aşıldı')
    return changes


def build_binary_patch_candidate(*, old_root, new_root, base_version, target_version,
                                 signing_private_key, pinned_public_key, output_dir):
    """Produce signed manifest and ZIP. Does not create an EXE or install anything."""
    _validate_versions(base_version, target_version)
    old, new = _paths(old_root, new_root)
    out, secret, pub = (no_links(p) for p in (output_dir, signing_private_key, pinned_public_key))
    if not out.is_dir() or any(out == p or out in p.parents or p in out.parents for p in (old, new)):
        raise ValueError('Çıktı klasörü kurulum görüntülerinden bağımsız olmalı')
    if not secret.is_file() or not pub.is_file() or secret.stat().st_size > 16384 or pub.stat().st_size > 8192:
        raise ValueError('İmza anahtarları eksik veya geçersiz')
    if any(out == p.parent or out in p.parents for p in (secret, pub)):
        raise ValueError('İmza anahtarları yama çıktı klasöründe olamaz')
    private = serialization.load_pem_private_key(secret.read_bytes(), password=None)
    public = serialization.load_pem_public_key(pub.read_bytes())
    if not isinstance(private, Ed25519PrivateKey) or not isinstance(public, Ed25519PublicKey):
        raise ValueError('Ed25519 imza anahtarları gerekli')
    if private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw) != public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw):
        raise ValueError('Özel anahtar sabitlenmiş yayıncıya ait değil')
    entries = _changes(old, new)
    archive_io = io.BytesIO()
    with zipfile.ZipFile(archive_io, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for entry in entries:
            path = new / entry['path']
            payload = path.read_bytes()
            if len(payload) != entry['size'] or _digest(payload) != entry['new_sha256']:
                raise ValueError('Hedef kaynak paketleme sırasında değişti')
            info = zipfile.ZipInfo(entry['path'], date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            zf.writestr(info, payload)
    archive = archive_io.getvalue()
    if len(archive) > _MAX_ARCHIVE:
        raise ValueError('Yama arşivi çok büyük')
    doc = {'schema': 1, 'kind': 'packpilot-binary-patch-candidate',
           'base_version': base_version, 'version': target_version,
           'archive_size': len(archive), 'archive_sha256': _digest(archive),
           'files': entries, 'installation_enabled': False, 'publication_authorized': False}
    raw = _canonical(doc)
    signature = private.sign(raw)
    public.verify(signature, raw)
    names = [out / ('PackPilot-' + target_version + '-binary-candidate' + ext)
             for ext in ('.zip', '.json', '.json.sig')]
    if any(p.exists() or p.is_symlink() for p in names):
        raise ValueError('Mevcut çıktının üzerine yazılamaz')
    written = []
    try:
        for p, content in zip(names, (archive, raw, signature)):
            with p.open('xb') as stream:
                stream.write(content)
            written.append(p)
        verify_binary_patch_candidate(archive=archive, manifest=raw, signature=signature,
                                      pinned_public_key=pub, old_root=old)
    except BaseException:
        for p in written:
            p.unlink(missing_ok=True)
        raise
    return tuple(names)


def verify_binary_patch_candidate(*, archive: bytes, manifest: bytes, signature: bytes,
                                  pinned_public_key, old_root=None, old_inventory=None):
    """Verify candidate against old disk snapshot OR externally verified file hashes."""
    pub = no_links(pinned_public_key)
    if not pub.is_file() or pub.stat().st_size > 8192:
        raise ValueError('Sabitlenmiş güven anahtarı bulunamadı')
    key = serialization.load_pem_public_key(pub.read_bytes())
    if not isinstance(key, Ed25519PublicKey) or not isinstance(signature, bytes) or len(signature) != 64:
        raise ValueError('Geçersiz güven anahtarı veya imza')
    if not isinstance(manifest, bytes) or len(manifest) > 128 * 1024:
        raise ValueError('Manifest boyutu geçersiz')
    key.verify(signature, manifest)
    doc = json.loads(manifest)
    if (not isinstance(doc, dict) or set(doc) != {'schema','kind','base_version','version',
            'archive_size','archive_sha256','files','installation_enabled','publication_authorized'}
            or type(doc['schema']) is not int or doc['schema'] != 1
            or doc['kind'] != 'packpilot-binary-patch-candidate'
            or doc['installation_enabled'] is not False or doc['publication_authorized'] is not False
            or _canonical(doc) != manifest):
        raise ValueError('Yama sözleşmesi geçersiz')
    _validate_versions(doc['base_version'], doc['version'])
    if (not isinstance(archive, bytes) or len(archive) > _MAX_ARCHIVE
            or type(doc['archive_size']) is not int or len(archive) != doc['archive_size']
            or not isinstance(doc['archive_sha256'], str) or not _SHA.fullmatch(doc['archive_sha256'])
            or _digest(archive) != doc['archive_sha256']):
        raise ValueError('Arşiv bütünlüğü geçersiz')
    if (old_root is None) == (old_inventory is None):
        raise ValueError('Tek bir eski sürüm doğrulama kaynağı gerekli')
    if old_inventory is not None:
        if not isinstance(old_inventory, dict) or not old_inventory:
            raise ValueError('İmzalı eski sürüm envanteri eksik')
        inventory = old_inventory
    else:
        old = no_links(old_root)
        inventory = _inventory(old)
    entries = doc['files']
    if not isinstance(entries, list) or not 0 < len(entries) <= _MAX_FILES:
        raise ValueError('Dosya listesi geçersiz')
    seen = set()
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        infos = zf.infolist()
        if len(infos) != len(entries):
            raise ValueError('Arşiv dosya listesi uyuşmuyor')
        for info, entry in zip(infos, entries):
            if (not isinstance(entry, dict) or set(entry) != {'path','old_sha256','new_sha256','size'}
                    or not isinstance(entry['path'], str)):
                raise ValueError('Dosya kaydı geçersiz')
            path = safe_relative_path(entry['path'])
            if (path.casefold() in seen or info.filename != path or info.is_dir()
                    or ((info.external_attr >> 16) & 0o170000) not in (0, 0o100000)
                    or Path(path).suffix.lower() not in _ALLOWED
                    or Path(path).name.casefold() in _PROTECTED):
                raise ValueError('Güvensiz veya tekrar eden yama yolu')
            seen.add(path.casefold())
            if (path not in inventory or not isinstance(entry['old_sha256'], str)
                    or not _SHA.fullmatch(entry['old_sha256'])
                    or inventory[path]['sha256'] != entry['old_sha256']
                    or not isinstance(entry['new_sha256'], str) or not _SHA.fullmatch(entry['new_sha256'])
                    or type(entry['size']) is not int or not 0 <= entry['size'] <= _MAX_FILE
                    or info.file_size != entry['size']):
                raise ValueError('Kurulu dosyanın temel sürümü veya dosya boyutu uyuşmuyor')
            data = zf.read(info)
            if len(data) != entry['size'] or _digest(data) != entry['new_sha256']:
                raise ValueError('Yama dosyası özeti uyuşmuyor')
    return {'base_version': doc['base_version'], 'version': doc['version'],
            'file_count': len(entries), 'installation_enabled': False}
