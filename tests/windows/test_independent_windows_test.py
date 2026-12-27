import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from build_receipt import sha256
from independent_windows_test import run
from tests.windows.test_common_windows_test_center import receipt_for
from windows_install_test_gate import CHECKS
from windows_trial_guest import stage_tools
from windows_trial_result import package_result
from windows_trial_service import trial


@pytest.fixture
def case(tmp_path):
    artifact, receipt = receipt_for(tmp_path)
    record = tmp_path / 'receipt.json'
    record.write_text(json.dumps(receipt), encoding='utf-8')
    key = Ed25519PrivateKey.generate()
    (tmp_path / 'tester.pem').write_bytes(key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    profile = tmp_path / 'runner.json'
    profile.write_text(json.dumps({'schema': 1, 'endpoint': 'https://test.example/windows-test',
                                  'trusted_test_key': 'tester.pem'}), encoding='utf-8')
    return artifact, record, profile, key


def observations(request):
    return {**{key: request[key] for key in ('app', 'version', 'artifact_sha256')},
            'publish_allowed': False, 'cleanup': 'completed', 'passed': True,
            'checks': {name: {'status': 'observations_passed', 'returncode': 0,
                             'observations': [{'kind': 'exists', 'passed': True}]} for name in CHECKS}}


def bundle(request, key, *, reset=True):
    return package_result(request, observations(request), machine_id='vm-test',
                          observed_updater_key_sha256='a' * 64, guest_reset_verified=reset, signing_key=key)


def test_service_roundtrip_verifies_signature_and_cleans_temporary_upload(case, monkeypatch):
    artifact, receipt, profile, key = case
    workspaces = []

    def controller(command, **kwargs):
        work = Path(command[-1])
        workspaces.append(work)
        request = json.loads((work / 'request.json').read_text())
        assert sha256(work / artifact.name) == sha256(artifact)
        (work / 'observations.json').write_text(json.dumps(observations(request)))
        (work / 'isolation.json').write_text(json.dumps({'session_id': request['session_id'],
            'machine_id': 'vm-test', 'installed_updater_key_sha256': 'a' * 64, 'guest_reset_verified': True}))

    monkeypatch.setattr('process_tree.run_owned_command', controller)

    def transport(_, original, request, **kwargs):
        return trial(request, io.BytesIO(original.read_bytes()), original.stat().st_size, ['controller'], key)

    result = run(artifact, receipt, profile, transport=transport)
    assert all(Path(path).is_file() for path in result.values())
    assert workspaces and all(not workspace.exists() for workspace in workspaces)
    assert sha256(artifact) == json.loads(Path(result['evidence']).read_bytes())['artifact_sha256']
    assert not list((artifact.parent / '.pilotage-independent-tests').glob('.receiving-*'))


@pytest.mark.parametrize('failure', ['replay', 'wrong-key', 'reset', 'path'])
def test_failed_results_are_not_retained(case, failure):
    artifact, receipt, profile, key = case

    def transport(_, original, request, **kwargs):
        if failure == 'replay':
            request = {**request, 'session_id': 'a' * 32}
        if failure == 'wrong-key':
            return bundle(request, Ed25519PrivateKey.generate())
        if failure == 'path':
            payload = io.BytesIO()
            with ZipFile(payload, 'w') as archive:
                archive.writestr('evidence.json', '{}')
                archive.writestr('evidence.sig', b'0' * 64)
                archive.writestr('../outside.txt', 'unsafe')
            return payload.getvalue()
        return bundle(request, key, reset=failure != 'reset')

    with pytest.raises(ValueError):
        run(artifact, receipt, profile, transport=transport)
    assert not list((artifact.parent / '.pilotage-independent-tests').glob('*'))


def test_stage_tools_only_accepts_pinned_binary(tmp_path):
    source = tmp_path / 'helper.exe'
    source.write_bytes(b'test helper')
    stage_tools({'helper.exe': {'path': str(source), 'sha256': sha256(source)}}, tmp_path / 'tools')
    assert (tmp_path / 'tools' / source.name).read_bytes() == source.read_bytes()
    with pytest.raises(ValueError, match='SHA-256'):
        stage_tools({'helper.exe': {'path': str(source), 'sha256': '0' * 64}}, tmp_path / 'bad')


def test_stage_tools_downloads_only_when_local_tool_missing(tmp_path, monkeypatch):
    from hashlib import sha256 as digest

    class Response(io.BytesIO):
        status = 200

    class Connection:
        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ('test.example', None, 60)

        def request(self, method, path):
            assert (method, path) == ('GET', '/helper.exe')

        def getresponse(self):
            return Response(b'downloaded helper')

        def close(self):
            pass

    monkeypatch.setattr('windows_trial_guest.http.client.HTTPSConnection', Connection)
    stage_tools({'helper.exe': {'path': str(tmp_path / 'missing.exe'),
                                 'url': 'https://test.example/helper.exe',
                                 'sha256': digest(b'downloaded helper').hexdigest()}}, tmp_path / 'tools')
    assert (tmp_path / 'tools' / 'helper.exe').read_bytes() == b'downloaded helper'
