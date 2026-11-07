"""Publish only after fresh remote byte verification and a target-bound approval."""
import hashlib
import json
from common_release import recheck
from common_release_signature_review import review
from release_remote_integrity import gh, verify
from release_version_guard import require_plan_newer


def approval_text(data):
    recheck(data)
    hashes = [(f['name'], f['sha256']) for f in data['files']]
    digest = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    return f"PUBLISH {data['repository']} {data['tag']} {digest}"


def publish(data, trusted_public_key, *, approval='', test_evidence=None, test_signature=None, trusted_test_key=None, api=gh):
    if approval != approval_text(data):
        raise ValueError('Bu dosyalara ve yayın hedefine bağlı açık onay gerekli')
    review(data, trusted_public_key)
    if not all((test_evidence, test_signature, trusted_test_key)):
        raise ValueError('Bağımsız imzalı Windows kurulum ve güncelleme testleri gerekli')
    from windows_install_test_gate import review as review_windows
    review_windows(data['files'][0]['path'], data['receipt'], test_evidence, test_signature, trusted_test_key, trusted_public_key)
    verify(data, draft=True, api=api)
    recheck(data)
    require_plan_newer(data, api=api)
    api('release', 'edit', data['tag'], '--repo', data['repository'], '--draft=false')
    return verify(data, draft=False, api=api)
