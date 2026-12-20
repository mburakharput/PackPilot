"""Fail-closed, local release candidate for a *delta-only* third-party update.

This is deliberately NOT a GitHub upload path. The existing Setup release
contract requires a Windows build receipt and cannot represent delta-only.
A publisher may consume a reviewed candidate only after adding a dedicated
remote contract, version continuity and explicit release authorization.
"""
import hashlib
import json
from pathlib import Path

from delivery_delta_builder import verify_signed_delivery_delta
from delivery_evidence import trusted_capability
from release_version_guard import _version_tuple
from secure_update import no_links


def _hash(value):
    return hashlib.sha256(value).hexdigest()


def _safe_file(path):
    path = no_links(path)
    if not path.is_file() or path.is_symlink():
        raise ValueError('Yayın dosyası güvenli değil')
    return path


def prepare_delta_only_candidate(*, assets, app_id, base_version, target_version,
                                 installed_updater, pinned_public_key,
                                 capability_raw, capability_signature,
                                 source_evidence=None):
    """Return a deterministic candidate bound to three existing signed assets.

    A local candidate is not an authorization to upload/publish. Full-Setup
    receipts, additional arbitrary assets and unknown source identity are not
    silently synthesized from ZIP input.
    """
    if not isinstance(assets, (tuple, list)) or len(assets) != 3:
        raise ValueError('Delta-only için ZIP, manifest ve imza gerekli')
    archive, manifest, signature = map(_safe_file, assets)
    if len({p.resolve() for p in (archive, manifest, signature)}) != 3:
        raise ValueError('Delta yayın dosyaları birbirinden bağımsız olmalı')
    if (archive.suffix.lower() != '.zip' or manifest.suffix.lower() != '.json'
            or signature.name != manifest.name + '.sig'
            or manifest.name != archive.stem + '.json'):
        raise ValueError('Delta ZIP, manifest ve imza adları uyuşmuyor')
    if _version_tuple(base_version) is None or _version_tuple(target_version) is None or _version_tuple(target_version) <= _version_tuple(base_version):
        raise ValueError('Delta hedef sürümü önceki sürümden ileri olmalı')
    cap = trusted_capability(capability_raw, capability_signature, pinned_public_key,
                             app_id=app_id, base_version=base_version,
                             target_version=target_version)
    doc = verify_signed_delivery_delta(
        archive.read_bytes(), manifest.read_bytes(), signature.read_bytes(), pinned_public_key,
        app_id=app_id, base_version=base_version, target_version=target_version,
        installed_updater=installed_updater)
    if doc['archive_name'] != archive.name or doc['capability_sha256'] != _hash(capability_raw) or doc['updater_sha256'] != cap['updater_sha256']:
        raise ValueError('Delta yayın paketi imzalı uygulama yeteneğiyle eşleşmiyor')
    if source_evidence is not None:
        if not isinstance(source_evidence, dict) or set(source_evidence) != {'kind', 'digest'} or source_evidence['kind'] not in ('git-commit', 'local-snapshot'):
            raise ValueError('Kaynak kanıtı geçersiz')
        digest = source_evidence['digest']
        expected_size = 40 if source_evidence['kind'] == 'git-commit' else 64
        if not isinstance(digest, str) or len(digest) != expected_size or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError('Kaynak kanıtı özeti geçersiz')
    files = [
        {'name': p.name, 'path': str(p.absolute()), 'size': p.stat().st_size,
         'sha256': _hash(p.read_bytes())}
        for p in (archive, manifest, signature)
    ]
    return {'schema': 'delivery-delta-only-candidate-v1', 'kind': 'delta-only',
            'app_id': app_id, 'base_version': base_version,
            'version': target_version, 'updater_sha256': cap['updater_sha256'],
            'capability_sha256': _hash(capability_raw),
            'source_evidence': source_evidence, 'files': files,
            'publishable': False, 'reason': 'Delta-only için uzaktan yayın ve kurulu güncelleyici kabul sözleşmesi henüz etkin değil'}


def recheck_delta_only_candidate(candidate, *, pinned_public_key, installed_updater,
                                 capability_raw, capability_signature):
    """Recheck all bytes; reject fields added after preparation and changes."""
    required = {'schema', 'kind', 'app_id', 'base_version', 'version',
                'updater_sha256', 'capability_sha256', 'source_evidence',
                'files', 'publishable', 'reason'}
    if (not isinstance(candidate, dict) or set(candidate) != required
            or candidate['schema'] != 'delivery-delta-only-candidate-v1'
            or candidate['kind'] != 'delta-only' or candidate['publishable'] is not False
            or not isinstance(candidate['reason'], str)):
        raise ValueError('Delta-only yayın adayı değiştirildi veya geçersiz')
    files = candidate['files']
    if not isinstance(files, list) or len(files) != 3:
        raise ValueError('Delta-only adayının dosyaları geçersiz')
    for item in files:
        if not isinstance(item, dict) or set(item) != {'name', 'path', 'size', 'sha256'}:
            raise ValueError('Yayın dosyası kaydı geçersiz')
        file = _safe_file(item['path'])
        if (file.name != item['name'] or file.stat().st_size != item['size']
                or _hash(file.read_bytes()) != item['sha256']):
            raise ValueError('Yayın adayının dosyaları değiştirildi')
    fresh = prepare_delta_only_candidate(
        assets=[f['path'] for f in files], app_id=candidate['app_id'],
        base_version=candidate['base_version'], target_version=candidate['version'],
        installed_updater=installed_updater, pinned_public_key=pinned_public_key,
        capability_raw=capability_raw, capability_signature=capability_signature,
        source_evidence=candidate['source_evidence'])
    if fresh != candidate:
        raise ValueError('Delta-only yayın adayı doğrulaması uyuşmuyor')
    return fresh


def prepare_contracted_delta_candidate(*, requested_mode='delta', **kwargs):
    """Attach a strict delta-only contract to the existing verified local candidate.

    Deliberately creates no GitHub draft: remote publication still needs the
    installed-updater acceptance/release-continuity contract and user approval.
    """
    from build_contracts import resolve_contract, validate_output_inventory
    candidate = prepare_delta_only_candidate(**kwargs)
    if requested_mode not in ('auto', 'delta'):
        raise ValueError('Delta-only adayı başka üretim sözleşmesine bağlanamaz')
    contract = resolve_contract(
        requested_mode, {'full': False, 'delta': True, 'patch_exe': False},
        app_id=candidate['app_id'], base_version=candidate['base_version'],
        target_version=candidate['version'])
    roles = ('delta-zip', 'delta-manifest', 'delta-signature')
    inventory = {role: {key: file[key] for key in ('name', 'size', 'sha256')}
                 for role, file in zip(roles, candidate['files'])}
    validate_output_inventory(contract, inventory)
    return {'contract': contract.record(), 'inventory': inventory,
            'candidate': candidate, 'publishable': False}


def recheck_contracted_delta_candidate(wrapped, *, pinned_public_key,
                                       installed_updater, capability_raw,
                                       capability_signature):
    """Recheck candidate signatures and the exact contract-bound output roles."""
    from build_contracts import validate_contract_record, validate_output_inventory
    if not isinstance(wrapped, dict) or set(wrapped) != {'contract', 'inventory', 'candidate', 'publishable'} or wrapped['publishable'] is not False:
        raise ValueError('Sözleşmeli yayın adayı geçersiz')
    contract = validate_contract_record(wrapped['contract'])
    if contract.effective != 'DELTA_ONLY':
        raise ValueError('Delta-only sözleşmesi gerekli')
    candidate = recheck_delta_only_candidate(
        wrapped['candidate'], pinned_public_key=pinned_public_key,
        installed_updater=installed_updater, capability_raw=capability_raw,
        capability_signature=capability_signature)
    if (contract.app_id != candidate['app_id'] or contract.base_version != candidate['base_version']
            or contract.target_version != candidate['version']):
        raise ValueError('İş sözleşmesi yayın kimliğiyle uyuşmuyor')
    validate_output_inventory(contract, wrapped['inventory'])
    expected = {role: {key: item[key] for key in ('name', 'size', 'sha256')}
                for role, item in zip(contract.required_assets, candidate['files'])}
    if expected != wrapped['inventory']:
        raise ValueError('Sözleşme dosyaları doğrulanmış adayla uyuşmuyor')
    return wrapped
