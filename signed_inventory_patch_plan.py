"""r397: produce a signed, non-installing binary patch candidate from a signed baseline.

A verified published Setup + its signed file sidecar supplies *old hashes*;
old source files and extraction of the Inno installer are not required.
"""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from delta_update import safe_relative_path
from packpilot_file_inventory import verify_inventory
from secure_update import no_links
from self_binary_patch_bundle import (
    _ALLOWED, _MAX_ARCHIVE, _MAX_FILE, _MAX_FILES, _PROTECTED,
    _canonical, _digest, _validate_versions, verify_binary_patch_candidate,
)
from self_update_planner import _inventory


def build_from_signed_baseline(*, baseline_manifest, baseline_signature, baseline_setup,
                               base_version, new_root, target_version,
                               signing_private_key, pinned_public_key, output_dir):
    """Create full-file candidate only. Never execute or install the patch.

    The local pinned key verifies BOTH the old sidecar and new patch signature.
    The caller must independently confirm the old Setup is an authorized release
    before using these files as a published baseline.
    """
    _validate_versions(base_version, target_version)
    setup = no_links(baseline_setup)
    new = no_links(new_root)
    secret = no_links(signing_private_key)
    pub = no_links(pinned_public_key)
    out = no_links(output_dir)
    if not new.is_dir() or not out.is_dir() or not setup.is_file():
        raise ValueError('Kurulum görüntüsü, temel Setup veya çıktı klasörü yok')
    if (out == new or out in new.parents or new in out.parents
            or out == setup.parent or out == secret.parent or out == pub.parent):
        raise ValueError('Yama çıktısı temel dosyalardan ve anahtarlardan bağımsız olmalı')
    for p, limit in ((secret, 16384), (pub, 8192)):
        if not p.is_file() or p.stat().st_size > limit:
            raise ValueError('Güvenilir imza anahtarı eksik veya bozuk')
    old_signed = verify_inventory(Path(baseline_manifest).read_bytes(),
                                  Path(baseline_signature).read_text(encoding='ascii'),
                                  pub, setup, base_version)
    old = {row['path']: {'sha256': row['sha256'], 'size': row['size']}
           for row in old_signed['files']}
    current = _inventory(new)
    if not current or set(old) != set(current):
        raise ValueError('Eklenen/silinen dosyalar için tam Setup gerekli')
    changes = []
    for path in sorted(old):
        if old[path] == current[path]:
            continue
        safe_relative_path(path)
        if Path(path).suffix.lower() not in _ALLOWED or Path(path).name.casefold() in _PROTECTED:
            raise ValueError('Korunan veya desteklenmeyen dosya: ' + path)
        if current[path]['size'] > _MAX_FILE:
            raise ValueError('Dosya yama boyut sınırını aşıyor')
        changes.append({'path': path, 'old_sha256': old[path]['sha256'],
                        'new_sha256': current[path]['sha256'], 'size': current[path]['size']})
    if not changes or len(changes) > _MAX_FILES:
        raise ValueError('Değişiklik yok veya yama dosya sayısı sınırı aşıldı')
    private = serialization.load_pem_private_key(secret.read_bytes(), password=None)
    public = serialization.load_pem_public_key(pub.read_bytes())
    if not isinstance(private, Ed25519PrivateKey) or not isinstance(public, Ed25519PublicKey):
        raise ValueError('Ed25519 anahtarları gerekli')
    raw_key = lambda key: key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if raw_key(private.public_key()) != raw_key(public):
        raise ValueError('Yama imza anahtarı sabit yayıncı anahtarıyla uyuşmuyor')
    archive_buffer = io.BytesIO()
    with zipfile.ZipFile(archive_buffer, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for row in changes:
            content = (new / row['path']).read_bytes()
            if len(content) != row['size'] or _digest(content) != row['new_sha256']:
                raise ValueError('Yeni sürüm paketlenirken değişti')
            info = zipfile.ZipInfo(row['path'], date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            zf.writestr(info, content)
    archive = archive_buffer.getvalue()
    if len(archive) > _MAX_ARCHIVE:
        raise ValueError('Yama arşivi boyut sınırını aşıyor')
    doc = {'schema': 1, 'kind': 'packpilot-binary-patch-candidate',
           'base_version': base_version, 'version': target_version,
           'archive_size': len(archive), 'archive_sha256': _digest(archive),
           'files': changes, 'installation_enabled': False, 'publication_authorized': False}
    raw = _canonical(doc)
    sig = private.sign(raw)
    public.verify(sig, raw)
    paths = tuple(out / f'PackPilot-{target_version}-binary-candidate{ext}'
                  for ext in ('.zip', '.json', '.json.sig'))
    if any(p.exists() or p.is_symlink() for p in paths):
        raise ValueError('Mevcut yama çıktısının üzerine yazılamaz')
    written = []
    try:
        for p, content in zip(paths, (archive, raw, sig)):
            with p.open('xb') as file:
                file.write(content)
            written.append(p)
        verify_binary_patch_candidate(archive=archive, manifest=raw, signature=sig,
                                      pinned_public_key=pub, old_inventory=old)
    except BaseException:
        for p in written:
            p.unlink(missing_ok=True)
        raise
    return paths
