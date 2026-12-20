"""Read-only, fail-closed delta discovery beside an already verified full release.

No patch is executed here.  A missing delta is ordinary full-Setup fallback;
malformed, untrusted or ambiguous delta assets must never become selectable.
"""
import hashlib
from pathlib import Path

from delta_update import (MAX_DELTA_BYTES, MAX_MANIFEST_BYTES, check_installed_base,
                          stage_verified_delta, verify_delta_manifest)
from secure_update import asset_url, download, load_policy, no_links


def delta_names(app, version):
    import re
    if not isinstance(app, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', app):
        raise ValueError('Uygulama kimliği geçersiz')
    if not isinstance(version, str) or not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}', version):
        raise ValueError('Sürüm geçersiz')
    manifest_name = f'{app}-{version}-delta.json'
    return manifest_name, manifest_name + '.sig'


def inspect_delta_release(policy_path, current_version, verified_full, release_assets, *, fetch=None,
                          installed_root=None):
    """Find optional same-tag signed delta, never trust unrelated release assets.

    release_assets is the GitHub asset-name list FROM the exact published,
    non-prerelease release already checked by the caller.  Returns None only
    when no delta is advertised.  Any partial/duplicated or invalid advertised
    delta raises an actionable error, without switching the install mode.
    """
    policy, _ = load_policy(policy_path)
    full = verified_full['manifest']
    if (full['app'] != policy['app'] or full['tag'] != policy['app'] + '-v' + str(full['version'])
            or not isinstance(release_assets, list)):
        raise ValueError('Doğrulanmış yayın veya GitHub dosya listesi geçersiz')
    manifest_name, sig_name = delta_names(policy['app'], full['version'])
    if not all(isinstance(name, str) for name in release_assets):
        raise ValueError('GitHub dosya listesi geçersiz')
    count_manifest, count_sig = release_assets.count(manifest_name), release_assets.count(sig_name)
    if count_manifest == count_sig == 0:
        return None
    if count_manifest != 1 or count_sig != 1:
        raise ValueError('Hızlı güncelleme manifesti veya imzası eksik/tekrarlı')
    reader = fetch or download
    raw = reader(asset_url(policy, full['tag'], manifest_name), MAX_MANIFEST_BYTES)
    signature = reader(asset_url(policy, full['tag'], sig_name), 64)
    manifest = verify_delta_manifest(raw, signature, policy_path, current_version)
    if manifest['version'] != full['version'] or manifest['tag'] != full['tag']:
        raise ValueError('Delta ve tam sürüm kimlikleri uyuşmuyor')
    if release_assets.count(manifest['archive_name']) != 1:
        raise ValueError('Delta ZIP GitHub yayınında tekil değil')
    if installed_root is not None:
        check_installed_base(manifest, installed_root)
    return {'manifest': manifest, 'raw': raw, 'signature': signature}


def stage_delta_candidate(policy_path, current_version, candidate, parent, *, fetch=None):
    """Download and stage a signed delta only; NEVER install it."""
    policy, _ = load_policy(policy_path)
    if not isinstance(candidate, dict) or not all(k in candidate for k in ('raw', 'signature')):
        raise ValueError('Delta adayı eksik')
    manifest = verify_delta_manifest(candidate['raw'], candidate['signature'], policy_path, current_version)
    payload = (fetch or download)(asset_url(policy, manifest['tag'], manifest['archive_name']), manifest['archive_size'])
    return stage_verified_delta(payload, manifest, no_links(parent))
