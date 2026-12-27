import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from release_repository_check import require_public_target, SHARED_ID


def public_response(**changes):
    return {'id': SHARED_ID, 'full_name': 'mburakharput/Software-Releases',
            'private': False, 'archived': False, 'disabled': False, **changes}


def test_known_rename_preserves_exact_repository_identity():
    result = require_public_target({'repository': 'mburakharput/uygulama-guncellemeleri',
        'source_repository': 'mburakharput/RunDows'}, api=lambda *a: json.dumps(public_response()))
    assert result['id'] == SHARED_ID and result['public'] is True


@pytest.mark.parametrize('changes', [{'private': True}, {'private': None}, {'archived': True},
    {'disabled': True}, {'id': SHARED_ID + 1}, {'id': True},
    {'full_name': 'other-owner/Software-Releases'}])
def test_wrong_private_or_disabled_repository_is_rejected(changes):
    with pytest.raises(ValueError):
        require_public_target({'repository': 'mburakharput/Software-Releases'},
            api=lambda *a: json.dumps(public_response(**changes)))


def test_arbitrary_redirect_and_source_alias_cannot_be_release_target():
    with pytest.raises(ValueError):
        require_public_target({'repository': 'owner/my-release'},
            api=lambda *a: json.dumps(public_response()))
    with pytest.raises(ValueError):
        require_public_target({'repository': 'mburakharput/Software-Releases',
            'source_repository': 'mburakharput/uygulama-guncellemeleri'},
            api=lambda *a: json.dumps(public_response()))


def test_readonly_legacy_repository_lookup_preserves_current_identity():
    endpoints = []

    def api(method, endpoint):
        endpoints.append((method, endpoint))
        return json.dumps(public_response())

    assert require_public_target({'repository': 'mburakharput/uygulama-guncellemeleri'},
        api=api)['id'] == SHARED_ID
    assert endpoints == [('api', 'repos/mburakharput/uygulama-guncellemeleri')]


@pytest.fixture
def local_signed_job(tmp_path):
    from common_job_workspace import create, record
    from local_source_prepare import _file_manifest, _source_fingerprint
    from recovery_storage import write
    from test_recipes import describe
    from build_receipt import sha256
    from common_artifact_receipt import create as receipt
    from tests.fixtures.schema2_fixture import store_windows_candidate
    job = create(tmp_path / 'Jobs', 'rundows', '1.2.3')
    source = job / 'source'
    (source / 'main.py').write_text('print("local synthetic fixture")')
    (source / 'tests').mkdir()
    (source / 'tests' / 'test_sample.py').write_text('def test_sample():\n    assert True\n')
    files, _ = _file_manifest(source)
    digest = _source_fingerprint(files)
    write(job / 'local-inputs.json', {'files': files, 'source_sha256': digest})
    record(job, 'source', {'kind': 'local-snapshot', 'source_sha256': digest, 'commit': None})
    report = job / 'tests.xml'
    report.write_text('<testsuite><testcase name="synthetic-proof-fixture"/></testsuite>')
    record(job, 'test', {'source_sha256': digest, 'report': report.name, 'sha256': sha256(report),
        'tests': 1, 'recipe': describe(source, 'rundows', '1.2.3'), 'report_kind': 'command-exit-checks'})
    artifact = job / 'output' / 'RunDows-1.2.3-Setup-x64.exe'
    from tests.fixtures.pe_structure_fixture import structured_pe
    data = bytearray(structured_pe())
    artifact.write_bytes(data)
    built = (store_windows_candidate(artifact, 'rundows', '1.2.3') and receipt(artifact, 'rundows', '1.2.3'))
    built.update(source_kind='local-snapshot', source_sha256=digest)
    record(job, 'build', {'artifact': artifact.name, 'receipt': built})
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    from signing_manager import enroll_key, fingerprint
    from common_job_sign import execute
    key = Ed25519PrivateKey.generate()
    private, public = tmp_path / 'private.pem', tmp_path / 'public.pem'
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo))
    settings = tmp_path / 'signing.json'
    enroll_key(settings, 'rundows', private, fingerprint(key))
    execute(job, settings, public)
    return job, public, digest


class Remote:
    """In-memory GitHub boundary, real local signatures and byte re-downloads."""
    def __init__(self, plan):
        self.plan, self.release, self.files, self.calls = plan, None, {}, []
        self.public = True

    def __call__(self, *args):
        self.calls.append(args)
        if args[0] == 'api':
            endpoint = args[-1]
            if endpoint == 'repos/' + self.plan['repository']:
                return json.dumps(public_response(private=not self.public))
            if endpoint.endswith('releases?per_page=100'):
                return '[]'
            if '/releases/tags/' in endpoint and self.release:
                return json.dumps({**self.release, 'assets': [{'name': name, 'size': len(content)} for name, content in self.files.items()]})
            raise subprocess.CalledProcessError(1, args, stderr='HTTP 404 Not Found')
        if args[:2] == ('release', 'create'):
            assert '--draft' in args and '--draft=false' not in args
            notes = args[args.index('--notes') + 1]
            assert self.plan['source_sha256'] in notes and 'commit doğrulaması iddia edilmez' in notes
            self.release = {'id': 1, 'tag_name': self.plan['tag'], 'draft': True, 'prerelease': False}
        elif args[:2] == ('release', 'upload'):
            for item in args[5:]:
                file = Path(item)
                self.files[file.name] = file.read_bytes()
        elif args[:2] == ('release', 'download'):
            target = Path(args[args.index('--dir') + 1])
            for name, payload in self.files.items():
                (target / name).write_bytes(payload)
        else:
            raise AssertionError(args)
        return ''


def test_local_snapshot_reaches_verified_draft_without_fabricated_commit(local_signed_job):
    from common_release_job import release_plan, draft
    from managed_job_evidence import require_candidate
    from common_job_workspace import state
    job, key, digest = local_signed_job
    assert require_candidate(job, app='rundows', trusted_key=key)['verified_steps'] == ['source', 'test', 'build', 'sign']
    plan = release_plan(job)
    assert plan['source_commit'] is None and plan['source_sha256'] == digest
    remote = Remote(plan)
    result = draft(job, (), key, authorized=True, api=remote)
    assert result['verified'] is True and result['draft'] is True
    assert state(job)['steps']['source']['commit'] is None
    assert len(remote.files) == len(plan['files'])
    assert not any(call[:2] == ('release', 'edit') for call in remote.calls)


def test_signed_local_source_binding_cannot_be_relabelled(local_signed_job):
    from common_release_job import release_plan
    from common_release_signature_review import review
    job, key, digest = local_signed_job
    plan = copy.deepcopy(release_plan(job))
    plan['source_sha256'] = plan['receipt']['source_sha256'] = 'b' * 64
    with pytest.raises(ValueError, match='İmzalı paket kaydı'):
        review(plan, key)


def test_local_source_without_signed_receipt_or_public_repo_never_uploads(local_signed_job):
    from common_release_job import release_plan
    from common_release_draft import create
    job, key, digest = local_signed_job
    plan = release_plan(job)
    remote = Remote(plan)
    remote.public = False
    with pytest.raises(ValueError, match='Public'):
        create(plan, key, authorized=True, api=remote)
    assert not any(call[0] == 'release' for call in remote.calls)
    stripped = copy.deepcopy(plan)
    stripped['files'] = [f for f in stripped['files'] if not f['name'].endswith('.signed-receipt.json.sig')]
    with pytest.raises(ValueError):
        create(stripped, key, authorized=True, api=remote)
    assert not any(call[0] == 'release' for call in remote.calls)


@pytest.mark.parametrize('data', [
    {'source_kind': 'local-snapshot', 'source_sha256': 'bad'},
    {'source_kind': 'local-snapshot', 'source_sha256': 'a' * 64, 'source_commit': 'b' * 40},
    {'source_kind': 'github', 'source_sha256': 'a' * 64}, {}])
def test_missing_or_conflicting_source_proof_is_rejected(data):
    from source_provenance import describe
    with pytest.raises(ValueError):
        describe(data)


def test_historical_tag_case_cannot_bypass_downgrade_guard():
    from release_version_guard import require_newer
    releases = [{'tag_name': 'kanal-i-zasyon-v0.5.10', 'draft': False, 'prerelease': False}]
    with pytest.raises(ValueError, match='ileri olmalı'):
        require_newer('kanalizasyon', '0.5.9', api=lambda *a: json.dumps(releases))


@pytest.mark.parametrize('flags', [{'draft': None, 'prerelease': False},
                                  {'draft': False}, {'draft': 0, 'prerelease': False}])
def test_ambiguous_release_state_cannot_be_counted_as_stable_or_missing(flags):
    from release_version_guard import require_newer
    with pytest.raises(ValueError, match='kilitlendi'):
        require_newer('rundows', '1.2.3', api=lambda *a:
            json.dumps([{'tag_name': 'RunDows-v1.2.4', **flags}]))
