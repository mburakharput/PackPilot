"""Read-only release package identity and signature review for any registered app.

The trust profile must be supplied from an independently verified record. A
local signing-key enrollment or an untrusted source manifest is not a trust pin.
This module NEVER publishes, creates a job or replaces an existing trust pin.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from signing_manager import SigningError, fingerprint, key_status, load_private
from local_source_prepare import _path_has_link_component

_FINGERPRINT = re.compile(r'[0-9a-f]{64}\Z')


def _regular(path: Path) -> Path:
    path = Path(path).expanduser().absolute()
    if _path_has_link_component(path) or not path.is_file():
        raise ValueError('Doğrulama dosyası eksik veya güvenli olmayan bağlantı içeriyor')
    return path


def verified_signing_key(config, app, trusted_fingerprint=None):
    record = key_status(config, app)
    if record is None:
        raise SigningError('İmza anahtarı tanımlı değil. Uygulamanın mevcut anahtarını tanıtın.')
    key = load_private(record['path'])
    actual = fingerprint(key)
    if actual != record.get('fingerprint'):
        raise SigningError('Kayıtlı Ed25519 anahtar dosyası değişmiş.')
    if trusted_fingerprint is not None and actual != trusted_fingerprint:
        raise SigningError('İmza anahtarı uygulamanın doğrulanmış güncelleme açık anahtarıyla eşleşmiyor')
    return key


def inspect_existing(app, artifact, signing_config, *, trust_profile, expected_version=None,
                     package_reader=None):
    """Inspect a package; output is non-publishing even when all local checks pass."""
    if package_reader is None:
        from release_from_result import inspect_setup
        package_reader = inspect_setup
    package = package_reader(artifact)
    if package.get('app') != app:
        raise ValueError('Setup paket kaydı seçilen uygulamayla eşleşmiyor')
    version = package.get('version')
    if not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?', version):
        raise ValueError('Paket kaydındaki sürüm geçersiz')
    if expected_version and version != expected_version:
        raise ValueError('Paket sürümü seçilen sürümle uyuşmuyor')
    if not isinstance(trust_profile, dict) or trust_profile.get('schema') != 1:
        raise ValueError('Bu uygulama için bağımsız doğrulanmış güncelleme güven profili tanımlı değil. Mevcut yayının açık anahtarını doğrulayıp eşleştirin.')
    profile = trust_profile.get('applications', {}).get(app)
    if not isinstance(profile, dict):
        raise ValueError('Seçili uygulamanın doğrulanmış açık anahtar parmak izi tanımlı değil; mevcut anahtarı eşleştirin.')
    pin = profile.get('trusted_fingerprint')
    if not isinstance(pin, str) or not _FINGERPRINT.fullmatch(pin):
        raise ValueError('Uygulamanın güvenilir Ed25519 açık anahtar parmak izi geçersiz')
    key = verified_signing_key(signing_config, app, pin)
    setup = _regular(package['artifact'])
    from build_receipt import sha256
    digest = sha256(setup)
    if digest != package.get('sha256'):
        raise ValueError('Setup SHA-256 değeri paket kaydıyla uyuşmuyor')
    # Explicit file names are part of the independently verified profile, not guessed
    # from the product name, technology, or file name.
    manifest_name = profile.get('manifest_name_pattern', '{stem}-manifest.json').replace('{stem}', setup.stem).replace('{version}', version)
    if Path(manifest_name).name != manifest_name or not manifest_name.endswith('.json'):
        raise ValueError('Güven profilindeki manifest dosyası adı geçersiz')
    manifest = setup.with_name(manifest_name)
    sig = setup.with_name(manifest_name + '.sig')
    checksum = setup.with_name(setup.name + '.sha256')
    present = all(p.is_file() and not _path_has_link_component(p) for p in (manifest, sig, checksum))
    verified = False
    problems = []
    if present:
        try:
            payload = _regular(manifest).read_bytes()
            if len(payload) > 1_048_576:
                raise ValueError('Manifest çok büyük')
            data = json.loads(payload)
            if (not isinstance(data, dict) or data.get('version') != version or
                    data.get('name') != setup.name or data.get('sha256') != digest or
                    data.get('size') != setup.stat().st_size):
                raise ValueError('Manifest paket kimliği veya SHA-256 ile eşleşmiyor')
            if profile.get('release_tag') and data.get('tag') != profile['release_tag'].replace('{version}', version):
                raise ValueError('GitHub sürüm etiketi doğrulanmış profille eşleşmiyor')
            sig_hex = _regular(sig).read_text('ascii').strip()
            if not re.fullmatch(r'[a-fA-F0-9]{128}', sig_hex):
                raise ValueError('Manifest imza biçimi geçersiz')
            key.public_key().verify(bytes.fromhex(sig_hex), payload)
            if _regular(checksum).read_text('utf-8').strip() != f'{digest}  {setup.name}':
                raise ValueError('Setup SHA-256 yan dosyası uyuşmuyor')
            verified = True
        except (ValueError, OSError, UnicodeError, InvalidSignature) as exc:
            problems.append('Manifest veya imza geçersiz: ' + str(exc))
    else:
        problems.append('Yerel manifest, imza veya SHA-256 dosyası eksik')
    return {'schema': 1, 'app': app, 'version': version, 'artifact': str(setup),
            'sha256': digest, 'trusted_key_fingerprint': pin,
            'registered_signing_key_matches_historical_manifest': True,
            'local_manifest_signature_verified': verified,
            'package_record_tests_passed': package.get('tested') is True,
            'installed_updater_trust_proven': False, 'release_eligible': False,
            'published': False,
            'missing': ([] if verified else ['signed_manifest_verified']) +
                       ['independent_windows_install_test', 'installed_updater_trust_proof',
                        'remote_draft_integrity', 'explicit_final_publication_approval'],
            'problems': problems}
