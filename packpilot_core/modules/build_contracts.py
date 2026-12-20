"""Immutable, fail-closed build contracts for the shared delivery engine.

A requested mode is a *policy*, while an effective contract is the concrete,
verified output.  AUTO must resolve to an effective contract before execution;
no producer or publisher may infer a missing installer receipt.
"""
from dataclasses import dataclass
import hashlib
import json

from delivery_mode_policy import MODES, choose_delivery, check_mode

SCHEMA = 'packpilot-build-contract-v1'
CONTRACT_OUTPUTS = {
    'PORTABLE_EXE_ONLY': ('portable_exe',),
    'DELTA_ONLY': ('delta',),
    'PATCH_EXE_ONLY': ('patch_exe',),
    'FULL_SETUP': ('full',),
    'FULL_PLUS_PATCH': ('full', 'delta'),
    'FULL_PLUS_PATCH_EXE': ('full', 'patch_exe'),
}
DELIVERABLES = {
    'portable_exe': ('portable-exe',),
    'delta': ('delta-zip', 'delta-manifest', 'delta-signature'),
    'patch_exe': ('patch-exe', 'patch-manifest', 'patch-signature'),
    'full': ('setup-exe', 'setup-manifest', 'setup-signature'),
}


def _identity(value):
    if not isinstance(value, str) or not value or len(value) > 128 or any(ch not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-' for ch in value):
        raise ValueError('Sözleşmede kayıtlı uygulama kimliği gerekli')
    return value


@dataclass(frozen=True)
class BuildContract:
    requested_mode: str
    effective: str
    outputs: tuple
    app_id: str
    target_version: str
    base_version: str | None
    evidence_sha256: str
    schema: str = SCHEMA

    @property
    def required_assets(self):
        return tuple(asset for step in self.outputs for asset in DELIVERABLES[step])

    def record(self):
        return {'schema': self.schema, 'requested_mode': self.requested_mode,
                'effective': self.effective, 'outputs': list(self.outputs),
                'app_id': self.app_id, 'target_version': self.target_version,
                'base_version': self.base_version, 'evidence_sha256': self.evidence_sha256,
                'required_assets': list(self.required_assets)}


def resolve_contract(mode, evidence, *, app_id, target_version, base_version=None):
    """Resolve against strictly verified capabilities, without file side effects.

    ``evidence`` comes from a trusted capability/layout check; three booleans
    are not themselves a trust proof. Consumers must re-verify artifacts.
    """
    check_mode(mode)
    _identity(app_id)
    from secure_update import version_tuple
    if version_tuple(target_version) is None:
        raise ValueError('Hedef sürüm geçersiz')
    chosen = choose_delivery(mode, evidence)
    needs_base = any(item not in ('full', 'portable_exe') for item in chosen)
    if needs_base:
        if base_version is None or version_tuple(base_version) is None or version_tuple(target_version) <= version_tuple(base_version):
            raise ValueError('Yama sözleşmesi için doğrulanmış ve eski bir temel sürüm gerekli')
    effective = next((key for key, outputs in CONTRACT_OUTPUTS.items() if outputs == chosen), None)
    if effective is None:
        raise ValueError('Üretim sözleşmesi karşılığı bulunamadı')
    canonical_evidence = json.dumps(evidence, sort_keys=True, separators=(',', ':')).encode('ascii')
    return BuildContract(mode, effective, chosen, app_id, target_version, base_version if needs_base else None,
                         hashlib.sha256(canonical_evidence).hexdigest())


def validate_contract_record(record):
    """Validate a frozen job record; current settings can never reselect it."""
    if not isinstance(record, dict) or set(record) != {'schema','requested_mode','effective','outputs','app_id','target_version','base_version','evidence_sha256','required_assets'} or record['schema'] != SCHEMA:
        raise ValueError('İş sözleşmesi kaydı eksik veya değiştirildi')
    check_mode(record['requested_mode'])
    _identity(record['app_id'])
    from secure_update import version_tuple
    if version_tuple(record['target_version']) is None:
        raise ValueError('İş sözleşmesi sürümü geçersiz')
    outputs = CONTRACT_OUTPUTS.get(record['effective'])
    if outputs is None or record['outputs'] != list(outputs):
        raise ValueError('İş sözleşmesi etkin çıktıları uyuşmuyor')
    if record['requested_mode'] == 'auto':
        pass
    elif record['requested_mode'] == 'portable_exe' and outputs != ('portable_exe',):
        raise ValueError('Taşınabilir EXE sözleşmesi başka çıktı içeriyor')
    elif record['requested_mode'] == 'delta' and outputs != ('delta',):
        raise ValueError('Delta-only sözleşmesi başka çıktı içeriyor')
    elif record['requested_mode'] == 'patch_exe' and outputs != ('patch_exe',):
        raise ValueError('Yama EXE sözleşmesi başka çıktı içeriyor')
    elif record['requested_mode'] == 'full' and outputs != ('full',):
        raise ValueError('Tam Setup sözleşmesi başka çıktı içeriyor')
    elif record['requested_mode'] == 'full_patch' and (len(outputs) != 2 or outputs[0] != 'full'):
        raise ValueError('Tam + Yama sözleşmesi geçersiz')
    if any(x not in ('full', 'portable_exe') for x in outputs):
        if record['base_version'] is None or version_tuple(record['base_version']) is None or version_tuple(record['base_version']) >= version_tuple(record['target_version']):
            raise ValueError('Yama temel sürümü geçersiz')
    elif record['base_version'] is not None:
        raise ValueError('Tam Setup veya taşınabilir EXE temel sürüme bağlı olamaz')
    if record['required_assets'] != [asset for step in outputs for asset in DELIVERABLES[step]]:
        raise ValueError('Sözleşme dosya yükümlülükleri değiştirildi')
    digest = record['evidence_sha256']
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('Kanıt özeti geçersiz')
    return BuildContract(record['requested_mode'], record['effective'], outputs,
                         record['app_id'], record['target_version'], record['base_version'], digest)


def validate_output_inventory(contract, inventory):
    """Exact artifact roles; a delta-only job cannot require/fake a Setup EXE."""
    if not isinstance(contract, BuildContract):
        raise ValueError('Doğrulanmış iş sözleşmesi gerekli')
    validate_contract_record(contract.record())
    if not isinstance(inventory, dict) or set(inventory) != set(contract.required_assets):
        raise ValueError('Sözleşmenin zorunlu yayın dosyaları eksik veya fazladan')
    for role, info in inventory.items():
        if (not isinstance(info, dict) or set(info) != {'name', 'size', 'sha256'}
                or not isinstance(info['name'], str) or not info['name']
                or '/' in info['name'] or '\\' in info['name'] or '..' in info['name']
                or type(info['size']) is not int or info['size'] <= 0
                or not isinstance(info['sha256'], str) or len(info['sha256']) != 64
                or any(c not in '0123456789abcdef' for c in info['sha256'])):
            raise ValueError('Yayın dosyası bilgisi geçersiz: ' + role)
    names = [item['name'].casefold() for item in inventory.values()]
    if len(names) != len(set(names)):
        raise ValueError('Yayın dosyası adları çakışıyor')
    return True
