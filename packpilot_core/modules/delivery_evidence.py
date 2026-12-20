"""Signed updater-capability gate for third-party applications.

This module never grants installer execution. A compatible updater must already be
installed and attest its exact application ID and safe external-file scope.
Trust anchors are supplied from a previously pinned application registration,
never from the freshly downloaded project or GitHub release.
"""
import hashlib
import json
import re
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from delta_update import safe_relative_path, MAX_FILE_BYTES, MAX_FILE_COUNT
from secure_update import no_links, version_tuple

_ALLOWED_SUFFIXES = frozenset(('.json', '.txt', '.css', '.qss', '.qm', '.svg', '.png',
                               '.jpg', '.jpeg', '.webp', '.ico'))
_ALLOWED_ROOTS = frozenset(('resources', 'translations', 'themes'))
_HEX = re.compile(r'[0-9a-f]{64}\Z')
_ID = re.compile(r'[a-zA-Z][a-zA-Z0-9_.-]{2,127}\Z')


def _read_small(path, limit):
    checked = no_links(path)
    if not checked.is_file() or checked.stat().st_size > limit:
        raise ValueError('Güncelleme yetenek dosyası eksik veya çok büyük')
    return checked.read_bytes()


def trusted_capability(raw, signature, pinned_public_key, *, app_id, base_version, target_version):
    """Verify exact signed install capability against an out-of-band pinned key."""
    if not isinstance(raw, bytes) or len(raw) > 65536 or not isinstance(signature, bytes) or len(signature) != 64:
        raise ValueError('İmzalı güncelleyici yeteneği geçersiz')
    key = serialization.load_pem_public_key(_read_small(pinned_public_key, 8192))
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Sabitlenmiş Ed25519 güven anahtarı gerekli')
    try:
        key.verify(signature, raw)
    except InvalidSignature as exc:
        raise ValueError('Güncelleyici yetenek imzası geçersiz') from exc
    try:
        data = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise ValueError('Güncelleyici yetenek belgesi JSON değil') from exc
    fields = {'schema', 'app_id', 'base_version', 'target_version', 'file_scope', 'updater', 'updater_sha256'}
    if not isinstance(data, dict) or set(data) != fields or type(data['schema']) is not int or data['schema'] != 1:
        raise ValueError('Güncelleyici yetenek şeması geçersiz')
    if not _ID.fullmatch(str(app_id)) or data['app_id'] != app_id:
        raise ValueError('Uygulama kimliği uyuşmuyor')
    if data['base_version'] != base_version or data['target_version'] != target_version:
        raise ValueError('Güncelleyici yeteneği bu sürüm çiftine ait değil')
    if version_tuple(target_version) <= version_tuple(base_version):
        raise ValueError('Güncelleme sürümü artmalı')
    # The proof attests that a compatible installer is distributed with the base.
    # A consumer must additionally verify the actual installed updater hash.
    if data['updater'] != 'installed-transactional-v1' or not isinstance(data['updater_sha256'], str) or not _HEX.fullmatch(data['updater_sha256']):
        raise ValueError('Uyumlu ve kimliği doğrulanmış kurulu güncelleyici gerekli')
    scope = data['file_scope']
    if not isinstance(scope, list) or not scope or len(scope) > 64 or len(set(scope)) != len(scope):
        raise ValueError('Güncellenebilir dosya kapsamı geçersiz')
    if any(not isinstance(s, str) or s not in _ALLOWED_ROOTS for s in scope):
        raise ValueError('Güncellenebilir kapsam sadece dış kaynak klasörleri olabilir')
    return data


def inventory(root):
    root = no_links(root)
    if not root.is_dir():
        raise ValueError('Sürüm dosya görüntüsü yok')
    found = {}
    folded = set()
    for path in root.rglob('*'):
        no_links(path)
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError('Kurulum içinde desteklenmeyen dosya türü')
        name = safe_relative_path(path.relative_to(root).as_posix())
        if name.casefold() in folded:
            raise ValueError('Kurulum dosyalarında büyük/küçük harf çakışması')
        folded.add(name.casefold())
        found[name] = path
    return found


def compare_installed_layouts(old_root, new_root, capability, *, installed_updater):
    """Require *complete* layouts; never patch only part of a changed program."""
    if not isinstance(capability, dict) or capability.get('updater') != 'installed-transactional-v1':
        raise ValueError('İmzalı ve doğrulanmış güncelleyici yeteneği gerekli')
    updater = no_links(installed_updater)
    if not updater.is_file() or not _HEX.fullmatch(str(capability.get('updater_sha256'))):
        raise ValueError('Kurulu güncelleyici bulunamadı')
    if hashlib.sha256(updater.read_bytes()).hexdigest() != capability['updater_sha256']:
        raise ValueError('Kurulu güncelleyici özeti yetenek kaydıyla uyuşmuyor')
    old = inventory(old_root)
    new = inventory(new_root)
    if not old or set(old) != set(new):
        raise ValueError('Kurulum içeriği eklendi/silindi; delta yerine tam Setup gerekli')
    changes = []
    for name in sorted(old):
        with old[name].open('rb') as stream:
            old_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
        with new[name].open('rb') as stream:
            new_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
        if old_hash == new_hash:
            continue
        parts = name.split('/')
        if (len(parts) < 2 or parts[0] not in capability['file_scope']
                or Path(name).suffix.lower() not in _ALLOWED_SUFFIXES):
            raise ValueError('Kod, EXE veya desteklenmeyen dosya değişti; tam Setup gerekli: ' + name)
        size = new[name].stat().st_size
        if size > MAX_FILE_BYTES:
            raise ValueError('Delta dosyası boyut sınırını aştı')
        changes.append({'path': name, 'old_sha256': old_hash,
                        'new_sha256': new_hash, 'size': size})
        if len(changes) > MAX_FILE_COUNT:
            raise ValueError('Delta dosya sayısı sınırını aştı')
    if not changes:
        raise ValueError('Paketlenecek değişiklik yok')
    return changes


def verified_delivery_capabilities(*, raw, signature, public_key, app_id,
                                   base_version, target_version, old_root, new_root,
                                   installed_updater, full_available=True):
    """Return the strict three-boolean evidence used by delivery_mode_policy."""
    cap = trusted_capability(raw, signature, public_key, app_id=app_id,
                             base_version=base_version, target_version=target_version)
    compare_installed_layouts(old_root, new_root, cap, installed_updater=installed_updater)
    # A signed capability proves ZIP delta eligibility, not an EXE builder.
    return {'full': bool(full_available), 'delta': True, 'patch_exe': False}
