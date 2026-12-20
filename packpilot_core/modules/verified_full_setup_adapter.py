"""Pinned-key verification for full Windows Setup outputs in a frozen contract.

The local signing step belongs to the pre-existing full Setup pipeline. This
adapter cannot sign an arbitrary executable or infer a missing signed receipt.
It accepts a producer only when its returned EXE, manifest and signature are
independently checked against the already registered publisher's Ed25519 key.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Callable

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from build_contracts import DELIVERABLES
from contract_job_runtime import ContractExecutionError
from secure_update import no_links

_SHA = re.compile(r'[0-9a-f]{64}\Z')
_EXE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*\.exe\Z', re.I)


def verify_full_setup_assets(contract, assets, *, pinned_public_key, manifest_app, expected_tag=None):
    """Check exactly three files and the detached signed release identity.

    This is verification of a *release artifact*, not a claim that the
    installer itself has been safely executed on Windows.
    """
    if 'full' not in contract.outputs or set(assets) != set(DELIVERABLES['full']):
        raise ContractExecutionError('Tam Setup çıktıları sözleşmeye uymuyor')
    if manifest_app != contract.app_id:
        raise ContractExecutionError('Tam Setup uygulama kimliği sözleşmeyle eşleşmiyor')
    exe, manifest, signature = (no_links(Path(assets[k])) for k in DELIVERABLES['full'])
    pub = no_links(Path(pinned_public_key))
    if not all(x.is_file() for x in (exe, manifest, signature, pub)):
        raise ContractExecutionError('Tam Setup imzalı dosyaları eksik')
    if exe.stat().st_size <= 0 or exe.stat().st_size > 1024 ** 3 or manifest.stat().st_size > 65536 or signature.stat().st_size > 256 or pub.stat().st_size > 8192:
        raise ContractExecutionError('Tam Setup dosya boyutu sınırları aşıldı')
    if not _EXE.fullmatch(exe.name) or '..' in exe.name or exe.open('rb').read(2) != b'MZ':
        raise ContractExecutionError('Tam Setup EXE dosya adı geçersiz')
    key = serialization.load_pem_public_key(pub.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ContractExecutionError('Kayıtlı tam Setup açık anahtarı Ed25519 değil')
    raw = manifest.read_bytes()
    try:
        encoded = signature.read_bytes().decode('ascii').strip()
        if not re.fullmatch(r'[a-fA-F0-9]{128}', encoded):
            raise ValueError('imza uzunluğu')
        key.verify(bytes.fromhex(encoded), raw)
    except Exception as exc:
        # Includes cryptography InvalidSignature; never accept a second key
        # sourced from the just-produced application/release bundle.
        raise ContractExecutionError('Tam Setup manifest imzası doğrulanamadı') from exc
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise ContractExecutionError('Tam Setup manifesti JSON değil') from exc
    tag = expected_tag if expected_tag is not None else f'{manifest_app}-v{contract.target_version}'
    if (not isinstance(data, dict) or set(data) !=
            {'schema','app','version','tag','name','size','sha256'} or
            type(data['schema']) is not int or data['schema'] != 1 or
            (data['app'],data['version'],data['tag'],data['name']) !=
            (manifest_app,contract.target_version,tag,exe.name) or
            type(data['size']) is not int or data['size'] != exe.stat().st_size or
            not isinstance(data['sha256'], str) or not _SHA.fullmatch(data['sha256'])):
        raise ContractExecutionError('Tam Setup manifest kimliği sözleşmeyle eşleşmiyor')
    digest = hashlib.sha256()
    with exe.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != data['sha256']:
        raise ContractExecutionError('Tam Setup dosyasının SHA-256 özeti yanlış')
    return data


def verified_full_setup_adapters(*, producer: Callable, pinned_public_key,
                                 manifest_app: str, expected_tag=None):
    """Inject an actual full Setup producer while preserving independent checks."""
    if not callable(producer) or not isinstance(manifest_app, str) or not manifest_app:
        raise ContractExecutionError('Doğrulanmış tam Setup üreticisi ve uygulama adı gerekli')

    def produce(contract):
        if 'full' not in contract.outputs:
            raise ContractExecutionError('İş sözleşmesi tam Setup istemiyor')
        return producer(contract)

    def verify(contract, assets):
        verify_full_setup_assets(contract, assets, pinned_public_key=pinned_public_key,
                                 manifest_app=manifest_app, expected_tag=expected_tag)
        return True

    return produce, verify
