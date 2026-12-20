"""Fail-closed signing bridge for already-supported updater manifest contracts."""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
from pathlib import Path
from path_safety import resolve_existing

from common_updater_compatibility import ASSET_PREFIX, required_assets
from github_sync import REPOSITORIES
from signing_manager import SigningError, fingerprint, key_status, load_private, public_pem

PINNED_UPDATE_PUBLIC_KEYS = {
    'rundows': '3caba05bf5756fda0b8bc2ffe7b23c8087521dcfda67ce465d45cc6fd371c008',
    'mediasist': '89827de7d64c2802ffc7095d3df77d92c0408090e494f02e98c2a58268fac304',
}


def verify_signing_readiness(app, source, signing_config, *, expected_version=None,
                             trusted_keys=None):
    """Verify app config, existing enrollment and the pinned updater public key."""
    keys = PINNED_UPDATE_PUBLIC_KEYS if trusted_keys is None else trusted_keys
    from common_updater_compatibility import _contract
    try:
        contract = _contract(app)
    except ValueError as exc:
        raise SigningError('Bu uygulamanın güncelleme imza sözleşmesi doğrulanmadı; imza oluşturulmadı') from exc
    if contract not in keys:
        raise SigningError('Bu uygulamanın güncelleme imza sözleşmesi doğrulanmadı; imza oluşturulmadı')
    root = resolve_existing(source)
    config_path = root / 'release-config.json'
    if config_path.is_symlink() or not config_path.is_file():
        raise SigningError('Güvenilir updater yapılandırması bulunamadı')
    try:
        config = json.loads(config_path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SigningError('Updater imza yapılandırması okunamadı') from exc
    if not isinstance(config, dict):
        raise SigningError('Updater imza yapılandırması geçersiz')
    public_hex = config.get('signing_public_key')
    if (not isinstance(public_hex, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', public_hex)
            or public_hex.casefold() != keys[contract].casefold()):
        raise SigningError('Uygulamanın güncelleyici açık anahtarı sabit güven profiliyle uyuşmuyor')
    if config.get('asset_prefix') != ASSET_PREFIX[contract]:
        raise SigningError('Updater uygulama kimliği imza profiliyle uyuşmuyor')
    # Dynamic repository selection must match the source updater contract.
    # A newly selected target never silently rewrites an installed updater.
    from common_release_layout import layout
    from release_center_profiles import configured_mapping
    from release_config_binding import verify_fields
    mapping = configured_mapping(Path.home() / '.package-pilotage' / 'release-center.json')
    selected_id = mapping.get('default_repository_id')
    version_for_target = config.get('version')
    try:
        chosen_repository = layout(app, version_for_target).release_repository
    except ValueError as exc:
        # Existing pinned-contract CLI signing can run without a GUI registry.
        # This is NOT authorization to create a GitHub release: publication
        # still requires a uniquely registered identity and selected target.
        if (app == contract and selected_id is None and
                config.get('repository') == mapping.get('default_public_repository')):
            chosen_repository = mapping['default_public_repository']
        else:
            raise SigningError('Kayıtlı uygulamanın yayın hedefi doğrulanamadı') from exc
    try:
        verify_fields(config, chosen_repository, selected_id)
    except ValueError as exc:
        raise SigningError(str(exc)) from exc
    version = config.get('version')
    if (not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?', version)
            or expected_version and version != expected_version):
        raise SigningError('Updater sürümü paket sürümüyle uyuşmuyor')
    try:
        required_assets(app, version)
    except ValueError as exc:
        raise SigningError('Mevcut updater manifest sözleşmesi doğrulanamadı') from exc

    try:
        trusted_raw = bytes.fromhex(public_hex)
    except ValueError as exc:
        raise SigningError('Güvenilir updater açık anahtarı okunamadı') from exc
    if len(trusted_raw) != 32:
        raise SigningError('Güvenilir updater Ed25519 anahtar uzunluğu geçersiz')
    trusted_fingerprint = hashlib.sha256(trusted_raw).hexdigest()
    record = key_status(signing_config, app)
    # Legacy signing enrollment may be filed under the independently pinned
    # updater-contract identity; fingerprint comparison remains mandatory.
    if record is None and contract != app:
        record = key_status(signing_config, contract)
    if record is None:
        raise SigningError('Bu uygulamanın mevcut imza anahtarı kayıtlı değil; yeni anahtar oluşturulmadı')
    try:
        private = load_private(record['path'])
        from cryptography.hazmat.primitives import serialization
        actual_raw = private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    except (SigningError, KeyError, ValueError, TypeError) as exc:
        raise SigningError('Kayıtlı uygulama anahtarı doğrulanamadı') from exc
    if (fingerprint(private) != record['fingerprint'] or actual_raw != trusted_raw
            or record['fingerprint'] != trusted_fingerprint):
        raise SigningError('Kayıtlı özel anahtar uygulamanın güvenilir updater anahtarıyla uyuşmuyor')
    return {'app': app, 'version': version, 'trusted_key_fingerprint': trusted_fingerprint,
            'source_repository': __import__('github_sync').repositories().get(app, ''), 'release_repository': chosen_repository,
            'manifest_assets': list(required_assets(app, version)),
            'trusted_public_pem': public_pem(private)}


def sign_candidate(app, source, output, signing_config, *, started_at, source_commit=None,
                   trusted_keys=None, emit=print, authenticode='not-required', authenticode_thumbprint=None):
    """Sign exactly one newly-created candidate and independently verify every updater file."""
    ready = verify_signing_readiness(app, source, signing_config,
                                     expected_version=None, trusted_keys=trusted_keys)
    if source_commit is not None and not re.fullmatch(r'[0-9a-f]{40}', source_commit):
        raise SigningError('Kaynak commit kanıtı geçersiz')
    root = resolve_existing(output)
    expected_artifact, expected_manifest, expected_manifest_sig = ready['manifest_assets']
    from build_receipt import verify_receipt
    candidates = []
    for receipt_path in root.rglob('*.receipt.json'):
        if receipt_path.is_symlink() or not receipt_path.is_file():
            continue
        try:
            data = json.loads(receipt_path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        # Schema=2 keeps identity in the delivery record. Never trust fields
        # copied from an unchecked JSON document; normalize the verified receipt.
        artifact = receipt_path.with_name(expected_artifact)
        if (receipt_path.name != expected_artifact + '.receipt.json'
                or not artifact.is_file() or artifact.is_symlink()
                or artifact.stat().st_mtime < started_at - 1):
            continue
        try:
            verified = verify_receipt(artifact, data)
        except (OSError, ValueError):
            continue
        if (verified.get('app') != app or verified.get('version') != ready['version']
                or verified.get('file') != expected_artifact
                or verified.get('kind') != 'windows'):
            continue
        candidates.append((artifact, verified))
    if len(candidates) != 1:
        raise SigningError('Tek ve yeni doğrulanmış kurulum adayı bulunamadı; imza oluşturulmadı')
    artifact, base_receipt = candidates[0]

    # Authenticode rewrites the EXE, so it must be final and verified before the
    # SHA-256/Ed25519 evidence is created; it never replaces the Ed25519 chain.
    authenticode_status = 'not-checked'
    if authenticode not in ('not-required', 'required'):
        raise SigningError('Authenticode ilkesi geçersiz')
    if authenticode == 'required':
        from packpilot_core.services.authenticode_candidate import require_authenticode
        from packpilot_core.errors import SecurityError
        emit('SIGNING_STAGE=authenticode-verify')
        try:
            proof = require_authenticode(artifact, thumbprint=authenticode_thumbprint)
        except SecurityError as exc:
            raise SigningError('Authenticode doğrulanamadı; Ed25519 imzası oluşturulmadı: ' + str(exc)) from exc
        authenticode_status = 'valid'

    from common_artifact_receipt import create
    receipt = create(artifact, app, ready['version'], commit=source_commit)
    from common_receipt_signing import sign
    with tempfile.TemporaryDirectory(prefix='pm-trusted-updater-key-') as temporary:
        trusted_pem = Path(temporary) / 'trusted-updater.pem'
        trusted_pem.write_bytes(ready['trusted_public_pem'])
        emit('SIGNING_STAGE=signing')
        signed = sign(artifact, receipt, signing_config, trusted_pem)
        emit('SIGNING_STAGE=integrity-check')
        manifest_path = artifact.with_name(expected_manifest)
        manifest_signature = artifact.with_name(expected_manifest_sig)
        from update_manifest import verify as verify_manifest
        manifest = verify_manifest(artifact, manifest_path, manifest_signature,
                                   trusted_pem, app, ready['version'])
        digest = __import__('build_receipt').sha256(artifact)
        if digest != receipt['sha256'] or manifest['sha256'] != digest:
            raise SigningError('Manifest ve kurulum SHA-256 değerleri uyuşmuyor')
        signature_path = artifact.with_name(artifact.name + '.sig')
        sha_path = artifact.with_name(artifact.name + '.sha256')
        signed_receipt = artifact.with_name(artifact.name + '.signed-receipt.json')
        signed_receipt_sig = signed_receipt.with_name(signed_receipt.name + '.sig')
        evidence_files = [artifact, signature_path, sha_path, manifest_path,
                          manifest_signature, signed_receipt, signed_receipt_sig]
        if any(not path.is_file() or path.is_symlink() for path in evidence_files):
            raise SigningError('İmza kanıt dosyalarından biri eksik; imzalama başarılı sayılmadı')
        if signed.get('app') != app or signed.get('version') != ready['version']:
            raise SigningError('İmzalı receipt uygulama/sürüm bilgisi uyuşmuyor')
        return {
            'app': app,
            'status': 'verified',
            'version': ready['version'],
            'artifact': artifact.name,
            'artifact_sha256': digest,
            'manifest': manifest_path.name,
            'manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            'manifest_signature': manifest_signature.name,
            'trusted_key_fingerprint': ready['trusted_key_fingerprint'],
            'package_signature_verified': True,
            'manifest_signature_verified': True,
            'signed_receipt_signature_verified': True,
            'authenticode_status': authenticode_status,
            'published': False,
            'evidence_files': [str(path) for path in evidence_files[1:]],
        }


def signing_support(app):
    return app in PINNED_UPDATE_PUBLIC_KEYS


def trusted_updater_public_pem(app):
    """Return only the public key pinned for package review; never load a private key."""
    raw_hex = PINNED_UPDATE_PUBLIC_KEYS.get(app)
    if not isinstance(raw_hex, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', raw_hex):
        raise SigningError(
            'Güncelleme imzası için güvenilir açık anahtar tanımlı veya doğrulanmış değil. '
            'İşlem durduruldu; yayın yapılmadı. '
            'PackPilot > Uzman Modu > İmza ve Güvenlik > Gelişmiş araçlar bölümünde '
            '"Anahtarı tanıt / değiştir" ile mevcut uygulama anahtarını kontrol edin. '
            'Kayıtlı anahtarın parmak izi, kurulu uygulamanın güvendiği açık anahtar ile '
            'bağımsız olarak eşleştirilmelidir. Yalnızca anahtar eklemek güven ilişkisini '
            'otomatik kurmaz; yeni anahtar oluşturup eski sürümlerin güncellemesini bozmayın.')
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(raw_hex))
        return public.public_bytes(serialization.Encoding.PEM,
                                   serialization.PublicFormat.SubjectPublicKeyInfo)
    except (ValueError, TypeError) as exc:
        raise SigningError('Sabit updater açık anahtarı geçersiz') from exc
