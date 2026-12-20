"""Build the test-service response on the trusted host outside the guest."""
import io
import json
import re
from zipfile import ZIP_DEFLATED, ZipFile

from independent_windows_test import EVIDENCE, SIGNATURE
from windows_install_test_gate import CHECKS


def package_result(request, result, *, machine_id, observed_updater_key_sha256,
                   guest_reset_verified, signing_key):
    """The host supplies observations from its own guest and confirms disposal."""
    session = request.get('session_id')
    if (guest_reset_verified is not True or result.get('passed') is not True
            or result.get('cleanup') != 'completed' or result.get('publish_allowed') is not False
            or not isinstance(session, str) or not re.fullmatch(r'[a-f0-9]{32}', session)
            or not isinstance(machine_id, str) or not 1 <= len(machine_id) <= 128
            or not isinstance(observed_updater_key_sha256, str)
            or not re.fullmatch(r'[a-f0-9]{64}', observed_updater_key_sha256)
            or any(request.get(key) != result.get(key) or not request.get(key)
                   for key in ('app', 'version', 'artifact_sha256'))):
        raise ValueError('Misafir test sonucu, temizlik veya Setup kimliği doğrulanamadı.')
    checks = result.get('checks')
    if not isinstance(checks, dict) or set(checks) != set(CHECKS):
        raise ValueError('Altı Windows testi tamamlanmalı.')
    from hashlib import sha256
    files, proof = {}, {}
    for name in CHECKS:
        check = checks[name]
        observations = check.get('observations')
        if (check.get('status') != 'observations_passed' or check.get('returncode') != 0
                or not isinstance(observations, list) or not observations
                or any(item.get('passed') is not True for item in observations)):
            raise ValueError('Eksik veya başarısız Windows testi: ' + name)
        filename = name + '.json'
        # Keep command output and guest-local paths out of the response.
        files[filename] = json.dumps({'check': name, 'returncode': 0, 'observations': [
            {'kind': item['kind'], 'passed': True} for item in observations]}).encode('utf-8')
        proof[name] = {'status': 'passed', 'file': filename, 'sha256': sha256(files[filename]).hexdigest()}
    evidence = {'schema': 1, 'platform': 'win32', 'machine_id': machine_id, 'session_id': session,
                'app': request['app'], 'version': request['version'], 'artifact_sha256': request['artifact_sha256'],
                'installed_updater_key_sha256': observed_updater_key_sha256, 'checks': proof}
    payload = json.dumps(evidence, sort_keys=True, ensure_ascii=True).encode('ascii')
    output = io.BytesIO()
    with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
        archive.writestr(EVIDENCE, payload)
        archive.writestr(SIGNATURE, signing_key.sign(payload))
        for name, data in files.items():
            archive.writestr(name, data)
    return output.getvalue()
