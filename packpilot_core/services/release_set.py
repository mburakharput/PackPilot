"""Separate, signed channel/architecture release-set candidate protocol.

The legacy schema-1 updater never consumes this document. This module only
verifies local candidate bytes; it neither selects a remote release nor grants
publication/install authority. Setup bootstrap PE architecture is not proof of
installed payload architecture. The latter requires independent acceptance.
"""
from __future__ import annotations

import hashlib
import json
import re
import os
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from packpilot_core.errors import ReleaseError
from packpilot_core.storage import open_stable_regular, regular_file_stamp
from packpilot_core.services.release_manager import VALID_ARCHS, VALID_CHANNELS
from release_repository_identity import validate_id
from packpilot_core.modules.windows_pe_structure import validate_pe_structure
from secure_update import version_tuple, MAX_INSTALLER

MAX_MANIFEST = 64 * 1024
MAX_DEPENDENCY_INVENTORY = 4 * 1024 * 1024

_ARCH_PREFIXES = {
    'x86': ('i686-', 'i586-', 'win-x86'),
    'x64': ('x86_64-', 'amd64-', 'win-x64'),
    'arm64': ('aarch64-', 'arm64-', 'win-arm64'),
}

def _is_reserved_windows_name(name: str) -> bool:
    checker = getattr(os.path, 'isreserved', None)
    if callable(checker):
        return bool(checker(name))
    stem = name.split('.', 1)[0].rstrip(' .').upper()
    reserved = {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$'}
    return stem in reserved or bool(re.fullmatch(r'(?:COM|LPT)(?:[1-9]|[¹²³])', stem))



def read_bytes(path, limit):
    with open_stable_regular(path) as f:
        result = f.read(limit + 1)
    if len(result) > limit:
        raise ReleaseError('Kanıt boyut sınırını aşıyor.')
    return result


def signed_json(document, signature, trusted_key):
    raw = read_bytes(document, MAX_MANIFEST)
    sig = read_bytes(signature, 256).decode('ascii').strip()
    if not re.fullmatch(r'[0-9a-fA-F]{128}', sig):
        raise ReleaseError('ASCII hex Ed25519 imzası gerekli.')
    key = serialization.load_pem_public_key(read_bytes(trusted_key, 65536))
    if not isinstance(key, Ed25519PublicKey):
        raise ReleaseError('Bağımsız güvenilir Ed25519 açık anahtarı gerekli.')
    try:
        key.verify(bytes.fromhex(sig), raw)
    except InvalidSignature as exc:
        raise ReleaseError('İmzalı belge doğrulanamadı.') from exc
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ReleaseError('Belgede yinelenen alan var.')
            result[k] = v
        return result
    data = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ReleaseError('İmzalı belge nesne olmalı.')
    return data, hashlib.sha256(raw).hexdigest()


def release_set_tag(app, version, channel):
    if not isinstance(app, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', app):
        raise ReleaseError('Uygulama kimliği geçersiz.')
    version_tuple(version)
    if channel not in VALID_CHANNELS:
        raise ReleaseError('Yayın kanalı geçersiz.')
    # Intentionally cannot match the legacy app-vVERSION tag.
    return f'{app}-release-set-{channel}-v{version}'


def _file_record(path, expected_arch):
    path = Path(path).absolute()
    before = regular_file_stamp(path)
    if not 0 < before[2] <= MAX_INSTALLER:
        raise ReleaseError('EXE boyutu geçersiz.')
    observed = validate_pe_structure(path)
    if observed != expected_arch:
        raise ReleaseError('EXE mimarisi hedefle uyuşmuyor.')
    digest = hashlib.sha256()
    with open_stable_regular(path) as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(chunk)
    if regular_file_stamp(path) != before:
        raise ReleaseError('EXE inceleme sırasında değişti.')
    return {'name': path.name, 'size': before[2], 'sha256': digest.hexdigest()}


def _triple_matches_architecture(triple, architecture):
    if not isinstance(triple, str) or len(triple) > 128:
        return False
    folded = triple.casefold()
    return (any(folded.startswith(prefix) for prefix in _ARCH_PREFIXES[architecture])
            and ('windows' in folded or folded.startswith('win-')))


def _toolchain_record(value):
    if (not isinstance(value, dict) or set(value) != {'compiler', 'version', 'sdk'}
            or any(not isinstance(value[k], str) or not value[k].strip() or len(value[k]) > 128
                   or any(ord(ch) < 32 for ch in value[k]) for k in ('compiler', 'version', 'sdk'))):
        raise ReleaseError('Derleyici, sürümü ve SDK her mimari için imzalı olmalı.')
    return dict(value)


def _inventory_record(root, value, architecture, triple):
    if not isinstance(value, dict) or set(value) != {'name', 'size', 'sha256'}:
        raise ReleaseError('Bağımlılık envanteri kaydı geçersiz.')
    name = value['name']
    if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*\.json', name, re.I)
            or '..' in name or _is_reserved_windows_name(name)
            or type(value['size']) is not int or not 0 < value['size'] <= MAX_DEPENDENCY_INVENTORY
            or not isinstance(value['sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', value['sha256'])):
        raise ReleaseError('Bağımlılık envanteri adı, boyutu veya SHA-256 geçersiz.')
    raw = read_bytes(Path(root) / name, MAX_DEPENDENCY_INVENTORY)
    if len(raw) != value['size'] or hashlib.sha256(raw).hexdigest() != value['sha256']:
        raise ReleaseError('Mimariye bağlı bağımlılık envanteri değişmiş: ' + name)
    def unique(pairs):
        result = {}
        for key, item in pairs:
            if key in result:
                raise ReleaseError('Bağımlılık envanterinde yinelenen alan var.')
            result[key] = item
        return result
    try:
        document = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, UnicodeError) as exc:
        raise ReleaseError('Bağımlılık envanteri JSON biçimi geçersiz.') from exc
    if (not isinstance(document, dict) or set(document) != {'schema', 'architecture', 'target_triple', 'dependencies'}
            or type(document['schema']) is not int or document['schema'] != 1
            or document['architecture'] != architecture or document['target_triple'] != triple
            or not isinstance(document['dependencies'], list) or len(document['dependencies']) > 100_000
            or any(not isinstance(row, dict) for row in document['dependencies'])):
        raise ReleaseError('Bağımlılık envanteri mimari/target kaydı geçersiz.')
    return {'name': name, 'size': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def build_release_set_payload(directory, *, app, version, minimum_runtime, repository_id,
                              channel, architectures):
    """Create a locally measured, unsigned release-set payload for later signing."""
    validate_id(repository_id)
    if channel not in VALID_CHANNELS:
        raise ReleaseError('Yayın kanalı geçersiz.')
    version_tuple(version)
    version_tuple(minimum_runtime)
    if version_tuple(minimum_runtime) > version_tuple(version):
        raise ReleaseError('Minimum runtime yayın sürümünden büyük olamaz.')
    if not isinstance(architectures, dict) or not architectures or set(architectures) - VALID_ARCHS:
        raise ReleaseError('Yayın mimari kümesi geçersiz.')
    root = Path(directory).absolute()
    records = {}
    used_names = set()
    for architecture, item in architectures.items():
        if not isinstance(item, dict) or set(item) != {'name', 'target_triple', 'toolchain', 'dependency_inventory'}:
            raise ReleaseError('Her mimari için EXE, target triple, toolchain ve bağımlılık envanteri gerekli.')
        name = item['name']
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*\.exe', name, re.I) or '..' in name:
            raise ReleaseError('Güvenli mimari EXE adı gerekli.')
        if name.casefold() in used_names:
            raise ReleaseError('Mimariler aynı dosya adını paylaşamaz.')
        used_names.add(name.casefold())
        triple = item['target_triple']
        if not _triple_matches_architecture(triple, architecture):
            raise ReleaseError('Target triple mimariyle uyuşmuyor.')
        toolchain = _toolchain_record(item['toolchain'])
        inventory = _inventory_record(root, item['dependency_inventory'], architecture, triple)
        artifact = _file_record(root / name, architecture)
        if inventory['name'].casefold() in used_names:
            raise ReleaseError('EXE ve bağımlılık envanteri dosya adları çakışıyor.')
        used_names.add(inventory['name'].casefold())
        records[architecture] = {**artifact, 'target_triple': triple, 'toolchain': toolchain,
                                 'dependency_inventory': inventory}
    return {'schema': 3, 'app': app, 'version': version, 'minimum_runtime': minimum_runtime,
            'repository_id': repository_id, 'channel': channel,
            'tag': release_set_tag(app, version, channel), 'architectures': records}


def verify_release_set(document, signature, trusted_key, directory, *, app, repository_id,
                       selected_channel, selected_architecture, installed_version,
                       installed_channel, channel_switch_approved=False):
    """Validate every candidate file against an independently trusted signature.

    The requested channel/arch/repository come from trusted caller configuration,
    not the downloaded document. Numeric versions stay monotonic, even on an
    explicit channel switch. No automatic downgrade or channel migration.
    """
    validate_id(repository_id)
    if (selected_channel not in VALID_CHANNELS or installed_channel not in VALID_CHANNELS
            or selected_architecture not in VALID_ARCHS):
        raise ReleaseError('Seçili kanal veya mimari geçersiz.')
    if type(channel_switch_approved) is not bool:
        raise ReleaseError('Kanal geçişi onayı geçersiz.')
    channel_changed = installed_channel != selected_channel
    if channel_changed and not channel_switch_approved:
        raise ReleaseError('Yayın kanalı değişikliği açık kullanıcı onayı gerektirir.')
    data, digest = signed_json(document, signature, trusted_key)
    if (set(data) != {'schema','app','version','minimum_runtime','repository_id','channel','tag','architectures'}
            or type(data['schema']) is not int or data['schema'] != 3
            or data['app'] != app or type(data['repository_id']) is not int
            or data['repository_id'] != repository_id or data['channel'] != selected_channel
            or data['tag'] != release_set_tag(app, data['version'], selected_channel)):
        raise ReleaseError('İmzalı yayın seti kimliği, depo veya kanalla uyuşmuyor.')
    try:
        release_version = version_tuple(data['version'])
        minimum_runtime = version_tuple(data['minimum_runtime'])
        installed = version_tuple(installed_version, installed=True)
    except ValueError as exc:
        raise ReleaseError('Yayın sürümü veya minimum runtime geçersiz.') from exc
    if minimum_runtime > release_version or installed < minimum_runtime:
        raise ReleaseError('Kurulu sürüm minimum runtime koşulunu karşılamıyor.')
    if release_version <= installed:
        raise ReleaseError('Aynı veya eski sürüm reddedildi.')
    archs = data['architectures']
    if not isinstance(archs, dict) or not archs or set(archs) - VALID_ARCHS or selected_architecture not in archs:
        raise ReleaseError('Seçili mimari yayın setinde yok.')
    from packpilot_core.modules.path_safety import reject_reparse_path
    root = reject_reparse_path(Path(directory).absolute())
    seen = set()
    for arch, record in archs.items():
        fields = {'name','size','sha256','target_triple','toolchain','dependency_inventory'}
        if not isinstance(record, dict) or set(record) != fields:
            raise ReleaseError('Mimari kaydı geçersiz.')
        name = record['name']
        if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*\.exe', name, re.I)
                or '..' in name or _is_reserved_windows_name(name) or name.casefold() in seen
                or type(record['size']) is not int or not 0 < record['size'] <= MAX_INSTALLER
                or not isinstance(record['sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', record['sha256'])):
            raise ReleaseError('Mimari dosya adı, boyutu veya SHA-256 geçersiz.')
        seen.add(name.casefold())
        triple = record['target_triple']
        if not _triple_matches_architecture(triple, arch):
            raise ReleaseError('Target triple mimariyle uyuşmuyor.')
        toolchain = _toolchain_record(record['toolchain'])
        inventory = _inventory_record(root, record['dependency_inventory'], arch, triple)
        if _file_record(root / name, arch) != {k:record[k] for k in ('name','size','sha256')}:
            raise ReleaseError('İmzalı yayın seti dosyası değişmiş: ' + name)
        if inventory['name'].casefold() in seen:
            raise ReleaseError('Mimariler aynı bağımlılık envanterini paylaşamaz.')
        seen.add(inventory['name'].casefold())
    return {'schema': 2, 'manifest_sha256': digest, 'app': app, 'repository_id': repository_id,
            'channel': selected_channel, 'version': data['version'], 'tag': data['tag'],
            'architecture': selected_architecture, 'candidate': archs[selected_architecture],
            'minimum_runtime': data['minimum_runtime'], 'installed_channel': installed_channel,
            'channel_switch_approved': channel_changed and channel_switch_approved,
            'local_bytes_verified': True, 'installed_architecture_verified': False,
            'remote_verified': False, 'publication_authorized': False, 'installation_authorized': False}
