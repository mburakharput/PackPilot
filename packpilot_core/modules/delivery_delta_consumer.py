"""Offline consumer bridge for signed third-party resource-only deltas.

This does NOT execute installers or authorize mutations. The caller must be a
previously installed, authenticated update helper. Its only output is a durable
transaction prepared for the existing offline transactional engine.
"""
import hashlib
import io
import tempfile
import zipfile
from pathlib import Path

from delivery_delta_builder import verify_signed_delivery_delta
from delta_transaction import prepare_transaction, _validate_scope
from delta_update import MAX_FILE_BYTES, MAX_FILE_COUNT, safe_relative_path
from secure_update import no_links


def _hash(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def prepare_signed_delivery_transaction(*, archive, manifest_raw, manifest_signature,
                                        pinned_public_key, app_id, base_version,
                                        target_version, installed_updater, installed_root,
                                        transaction_parent):
    """Verify signed schema-2 package and installed base, then make backup/stage.

    A trusted Windows helper must independently prove process exit, app identity,
    privileges and explicit consent before calling apply_transaction.
    """
    installed = no_links(installed_root)
    parent = no_links(transaction_parent)
    updater = no_links(installed_updater)
    if not installed.is_dir() or not parent.is_dir() or not updater.is_file():
        raise ValueError('Kurulu uygulama, güncelleyici veya işlem klasörü bulunamadı')
    if installed == parent or installed in parent.parents or parent in installed.parents:
        raise ValueError('İşlem alanı kurulum dizininden bağımsız olmalı')
    doc = verify_signed_delivery_delta(
        archive, manifest_raw, manifest_signature, pinned_public_key,
        app_id=app_id, base_version=base_version, target_version=target_version,
        installed_updater=updater,
    )
    files = doc['files']
    if len(files) > MAX_FILE_COUNT or not files:
        raise ValueError('Yama dosya sayısı güvenli sınırı aştı')
    names = set()
    for entry in files:
        if not isinstance(entry, dict) or set(entry) != {'path', 'old_sha256', 'new_sha256', 'size'}:
            raise ValueError('Yama dosya kaydı geçersiz')
        relative = safe_relative_path(entry['path'])
        if relative.casefold() in names:
            raise ValueError('Yama dosyaları çakışıyor')
        names.add(relative.casefold())
        if type(entry['size']) is not int or not 0 <= entry['size'] <= MAX_FILE_BYTES:
            raise ValueError('Yama dosyası boyutu geçersiz')
        for field in ('old_sha256', 'new_sha256'):
            value = entry[field]
            if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
                raise ValueError('Yama dosyası özeti geçersiz')
    _validate_scope(doc)
    # Fail closed before any transaction is prepared: installed files must be
    # byte-exact originals, not merely matching file names.
    for entry in files:
        file = no_links(installed.joinpath(*entry['path'].split('/')))
        if not file.is_file() or _hash(file) != entry['old_sha256']:
            raise ValueError('Kurulu önceki sürüm dosyası uyuşmuyor')
    # All archive members must be regular files with exact signed identities.
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        members = zf.infolist()
        if len(members) != len(files):
            raise ValueError('Yama ZIP dosya listesi uyuşmuyor')
        for item, entry in zip(members, files):
            mode = (item.external_attr >> 16) & 0o170000
            if (item.filename != entry['path'] or item.is_dir() or mode not in (0, 0o100000)
                    or item.file_size != entry['size']):
                raise ValueError('Yama ZIP girişi güvenli değil')
    with tempfile.TemporaryDirectory(prefix='delivery-delta-verify-', dir=parent) as staging:
        stage = Path(staging)
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            for entry in files:
                target = stage.joinpath(*entry['path'].split('/'))
                target.parent.mkdir(parents=True, exist_ok=True)
                content = zf.read(entry['path'])
                if len(content) != entry['size'] or hashlib.sha256(content).hexdigest() != entry['new_sha256']:
                    raise ValueError('Yama ZIP dosyası değiştirilmiş')
                with target.open('xb') as stream:
                    stream.write(content)
        return prepare_transaction(doc, installed, stage, parent)
