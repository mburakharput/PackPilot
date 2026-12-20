"""Publish only after fresh remote byte verification and a target-bound approval."""
import hashlib
import json
from common_release import recheck
from common_release_signature_review import review
from release_remote_integrity import gh, verify, RemoteReleaseStateError
from release_version_guard import require_plan_newer
from release_repository_check import require_public_target


def first_release_approval(update_approval):
    if not update_approval.startswith('PUBLISH '):
        raise ValueError('Yayın onayı biçimi geçersiz.')
    return 'PUBLISH FIRST ' + update_approval[len('PUBLISH '):]


def approval_text(data):
    recheck(data)
    hashes = [(f['name'], f['sha256']) for f in data['files']]
    digest = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    return f"PUBLISH {data['repository']} {data['tag']} {digest}"


def windows_test_override_text(approval):
    return 'SKIP WINDOWS TEST ' + approval


def require_windows_test(data, approval, *, test_evidence=None, test_signature=None,
                         trusted_test_key=None, windows_test_override=None):
    inputs = (test_evidence, test_signature, trusted_test_key)
    if windows_test_override:
        if any(inputs) or windows_test_override != windows_test_override_text(approval):
            raise ValueError('Windows testini atlama onayı bu yayınla eşleşmiyor.')
        return {'status': 'skipped-with-approval', 'artifact_sha256': data['receipt']['sha256']}
    if not all(inputs):
        raise ValueError('Bağımsız Windows test kanıtı veya bu pakete ait açık atlama onayı gerekli.')
    from windows_install_test_gate import review as review_windows
    result = review_windows(data['files'][0]['path'], data['receipt'], *inputs)
    return {**result, 'status': 'verified'}


def publish(data, trusted_public_key, *, approval='', first_release=False, test_evidence=None,
            test_signature=None, trusted_test_key=None, windows_test_override=None, api=gh):
    expected = approval_text(data)
    if approval != (first_release_approval(expected) if first_release else expected):
        raise ValueError('Bu dosyalara ve yayın hedefine bağlı açık onay gerekli')
    review(data, trusted_public_key)
    from common_updater_compatibility import ASSET_PREFIX
    from release_signing_continuity import verify_previous
    product = ASSET_PREFIX.get(data['app'])
    if data['receipt']['kind'] != 'windows' or not product:
        raise ValueError('Bu paket için önceki imzalı Windows yayın sözleşmesi bulunamadı.')
    windows_test = require_windows_test(
        data, approval, test_evidence=test_evidence, test_signature=test_signature,
        trusted_test_key=trusted_test_key, windows_test_override=windows_test_override)
    if first_release:
        return {**_publish_verified_plan(data, api=api, first_release=True, manifest_app=product),
                'windows_test': windows_test}
    previous = verify_previous(data, trusted_public_key, manifest_app=product,
                               manifest_pattern=product + '-{version}-manifest.json', api=api)
    return {**_publish_verified_plan(data, api=api), 'signing_continuity_from': previous,
            'windows_test': windows_test}


def _publish_verified_plan(data, *, api, first_release=False, manifest_app='', progress=None):
    """Publish only after the caller has verified the release signatures."""
    try:
        verify(data, draft=True, api=api)
    except RemoteReleaseStateError as exc:
        if exc.draft is not False:
            raise
        require_public_target(data, api=api)
        if progress:
            progress(4, 'Yayın zaten açık. Uzak dosyalar yeniden doğrulanacak.')
            progress(5)
        return {**verify(data, draft=False, api=api), 'first_release': first_release,
                'reconciled': True}
    if progress:
        print('EXPERT_RELEASE_CHECK=draft', flush=True)
    recheck(data)
    require_plan_newer(data, api=api)
    require_public_target(data, api=api)
    if first_release:
        from common_release_layout import tag_prefix
        from release_version_guard import require_first_release
        require_first_release(data['app'], api=api, repository=data['repository'], manifest_app=manifest_app,
                              target_prefix=tag_prefix(data['tag'], data['version']))
    if progress:
        progress(4)
    api('release', 'edit', data['tag'], '--repo', data['repository'], '--draft=false')
    if progress:
        progress(5)
    return {**verify(data, draft=False, api=api), 'first_release': first_release}
