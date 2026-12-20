"""Shared fail-closed execution boundary for the five PackPilot output policies.

Every caller (Automatic, Expert and Publishing) should resolve a concrete
BuildContract, freeze it with the job and pass it unchanged to the producer.
This module deliberately does not synthesize patch executables or publication
approval. It allows only outputs the installed producer can actually create.
"""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from build_contracts import BuildContract, resolve_contract, validate_contract_record, validate_output_inventory
from delivery_mode_policy import current_generic_capabilities
from delivery_output_engine import resolve_verified_build_contract
from secure_update import no_links


class ContractExecutionError(ValueError):
    pass


def _canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('ascii')


@dataclass(frozen=True)
class FrozenContractJob:
    contract: BuildContract
    digest: str

    def record(self):
        return {'contract': self.contract.record(), 'digest': self.digest}


def freeze_job(contract):
    if not isinstance(contract, BuildContract):
        raise ContractExecutionError('Etkin üretim sözleşmesi gerekli')
    record = contract.record()
    validate_contract_record(record)
    return FrozenContractJob(contract, hashlib.sha256(_canonical(record)).hexdigest())


def load_frozen_job(record):
    if not isinstance(record, dict) or set(record) != {'contract', 'digest'}:
        raise ContractExecutionError('İş sözleşmesi kayıt biçimi geçersiz')
    if not isinstance(record['digest'], str) or len(record['digest']) != 64:
        raise ContractExecutionError('İş sözleşmesi özeti geçersiz')
    digest = hashlib.sha256(_canonical(record['contract'])).hexdigest()
    if digest != record['digest']:
        raise ContractExecutionError('İş sözleşmesi başlatıldıktan sonra değiştirildi')
    return FrozenContractJob(validate_contract_record(record['contract']), digest)


def generic_setup_gate(mode):
    """One canonical entry gate for existing full-Setup and portable-EXE Windows backend.

    This is NOT a delta eligibility check. A verified external delta layout
    must go through resolve_verified_job and its separate producer.
    """
    from delivery_mode_policy import choose_delivery
    chosen = choose_delivery(mode, current_generic_capabilities())
    if chosen not in (('full',), ('portable_exe',)):
        raise ContractExecutionError('Genel Windows derleyicisi yalnızca tam Setup veya taşınabilir EXE sözleşmesini destekliyor')
    return chosen


def resolve_verified_job(mode, *, app_id, base_version, target_version, **verification):
    """Resolve immutable real evidence; never treat a UI selection as proof."""
    contract = resolve_verified_build_contract(
        mode, app_id=app_id, base_version=base_version,
        target_version=target_version, **verification)
    return freeze_job(contract)


def _file_inventory(contract, outputs):
    """Hash actual produced files, with no inferred or invented signing assets."""
    if not isinstance(outputs, dict) or set(outputs) != set(contract.required_assets):
        raise ContractExecutionError('Üretilen dosyalar seçili sözleşmenin rollerine uymuyor')
    inventory = {}
    for role in contract.required_assets:
        path = no_links(Path(outputs[role]))
        if not path.is_file() or not path.name or path.stat().st_size <= 0:
            raise ContractExecutionError('Sözleşme çıktısı eksik veya güvensiz: ' + role)
        digest = hashlib.sha256()
        with path.open('rb') as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b''):
                digest.update(chunk)
        inventory[role] = {'name': path.name, 'size': path.stat().st_size,
                           'sha256': digest.hexdigest()}
    validate_output_inventory(contract, inventory)
    return inventory


def finish_job(frozen_record, outputs):
    """Check the exact frozen contract against artifacts before publication.

    Caller must separately verify signatures and publisher trust. Inventory
    hashes alone never authorize publication or installation.
    """
    job = load_frozen_job(frozen_record)
    inventory = _file_inventory(job.contract, outputs)
    return {'job': job.record(), 'inventory': inventory, 'publishable': False}


def recheck_finished_job(finished, outputs):
    if not isinstance(finished, dict) or set(finished) != {'job', 'inventory', 'publishable'} or finished['publishable'] is not False:
        raise ContractExecutionError('Üretim makbuzu geçersiz')
    job = load_frozen_job(finished['job'])
    now = _file_inventory(job.contract, outputs)
    if now != finished['inventory']:
        raise ContractExecutionError('Sözleşmeli dosyalar üretimden sonra değiştirildi')
    return finished
