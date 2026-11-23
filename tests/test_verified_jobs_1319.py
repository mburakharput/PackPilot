import json
import subprocess
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from common_job_workspace import create, record
from build_receipt import sha256
from managed_job_evidence import inspect_job, require_candidate


def test_fabricated_success_flags_never_pass(tmp_path):
    job = create(tmp_path / 'Jobs', 'rundows', '1.2.3')
    for stage in ('source', 'test', 'build', 'sign', 'draft', 'publish'):
        record(job, stage, {'verified': True})
    result = inspect_job(job)
    assert result['verified_steps'] == []
    assert result['remote_verification_required']
    with pytest.raises(ValueError):
        require_candidate(job, app='rundows')


@pytest.fixture
def tested_job(tmp_path):
    job = create(tmp_path / 'Jobs', 'rundows', '1.2.3')
    source = job / 'source'
    (source / 'main.py').write_text('print("safe fixture")')
    (source / 'tests').mkdir()
    (source / 'tests' / 'test_sample.py').write_text('def test_sample():\n    assert 1 == 1\n')
    def git(*args):
        return subprocess.run(['git', *args], cwd=source, check=True,
                              capture_output=True, text=True).stdout.strip()
    git('init')
    git('add', '.')
    git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-m', 'fixture')
    commit = git('rev-parse', 'HEAD')
    record(job, 'source', {'commit': commit})
    from test_recipes import describe
    recipe = describe(source, 'rundows', '1.2.3')
    report = job / 'tests.xml'
    report.write_text('<testsuite><testcase name="fixture" /></testsuite>')
    record(job, 'test', {'commit': commit, 'report': report.name, 'sha256': sha256(report),
                         'tests': 1, 'recipe': recipe})
    return job


def test_rechecks_source_report_recipe_and_artifact(tested_job):
    job = tested_job
    assert inspect_job(job)['verified_steps'] == ['source', 'test']
    artifact = job / 'output' / 'RunDows-1.2.3-Setup-x64.exe'
    pe = bytearray(256)
    pe[:2] = b'MZ'
    pe[60:64] = (128).to_bytes(4, 'little')
    pe[128:132] = b'PE\x00\x00'
    artifact.write_bytes(pe)
    from common_artifact_receipt import create as receipt
    from tests.schema2_fixture import store_windows_candidate
    from common_job_workspace import state
    commit = state(job)['steps']['source']['commit']
    record(job, 'build', {'artifact': artifact.name,
                         'receipt': (store_windows_candidate(artifact, 'rundows', '1.2.3', commit=commit) and receipt(artifact, 'rundows', '1.2.3', commit=commit))})
    assert require_candidate(job, app='rundows')['verified_steps'] == ['source', 'test', 'build']
    artifact.write_bytes(pe + b'changed')
    assert inspect_job(job)['verified_steps'] == ['source', 'test']


def test_changed_test_report_is_not_success(tested_job):
    (tested_job / 'tests.xml').write_text('<testsuite><testcase><failure/></testcase></testsuite>')
    assert inspect_job(tested_job)['verified_steps'] == ['source']


def test_source_mutation_invalidates_test(tested_job):
    (tested_job / 'source' / 'main.py').write_text('changed')
    assert inspect_job(tested_job)['verified_steps'] == []


def test_path_escape_is_rejected(tested_job):
    from common_job_workspace import state
    evidence = state(tested_job)['steps']['test']
    record(tested_job, 'test', {**evidence, 'report': '../outside.xml'})
    assert inspect_job(tested_job)['verified_steps'] == ['source']


def test_versions_are_scoped_sorted_and_never_integrity_proof():
    from release_center_versions import list_versions
    def run(command, **kwargs):
        return SimpleNamespace(stdout=json.dumps([[{
            'tag_name': tag, 'draft': draft, 'prerelease': False, 'id': i, 'assets': []}
            for i, (tag, draft) in enumerate([
                ('RunDows-v1.2.9', False), ('Other-v2.0.0', False), ('RunDows-v1.2.10', True)])]]))
    result = list_versions('rundows', run=run)
    assert [item['version'] for item in result] == ['1.2.10', '1.2.9']
    assert not any(item['integrity_verified'] for item in result)


def test_automatic_pipeline_requires_approval_before_any_work():
    from automatic_draft_pipeline import prepare
    with pytest.raises(ValueError, match='açık onay'):
        prepare('Jobs', 'rundows', '1.2.3', 'config', 'key')


def test_conflicting_source_and_resume_rejected():
    from automatic_draft_pipeline import prepare
    with pytest.raises(ValueError, match='eski iş akışında'):
        prepare('Jobs', 'rundows', '1.2.3', 'config', 'key',
                job='job', source='source', authorized=True)


def test_real_signatures_resume_without_resigning_or_duplicate_draft(tested_job, tmp_path, monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from signing_manager import enroll_key, fingerprint
    from common_artifact_receipt import create as receipt
    from tests.schema2_fixture import store_windows_candidate
    from common_job_workspace import state
    import common_release_job
    from automatic_draft_pipeline import continue_draft
    job = tested_job
    artifact = job / 'output' / 'RunDows-1.2.3-Setup-x64.exe'
    pe = bytearray(256)
    pe[:2] = b'MZ'
    pe[60:64] = (128).to_bytes(4, 'little')
    pe[128:132] = b'PE\x00\x00'
    artifact.write_bytes(pe)
    commit = state(job)['steps']['source']['commit']
    record(job, 'build', {'artifact': artifact.name,
                         'receipt': (store_windows_candidate(artifact, 'rundows', '1.2.3', commit=commit) and receipt(artifact, 'rundows', '1.2.3', commit=commit))})
    key = Ed25519PrivateKey.generate()
    private, public = tmp_path / 'private.pem', tmp_path / 'public.pem'
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo))
    config = tmp_path / 'signing.json'
    enroll_key(config, 'rundows', private, fingerprint(key))
    calls = []
    def draft(path, additional, trusted_key, *, authorized):
        assert authorized
        calls.append('draft')
        record(path, 'draft', {'plan': common_release_job.release_plan(path),
                                'verification': {'verified': True, 'draft': True}})
    def verify(path, trusted_key):
        calls.append('verify')
        return {'verified': True, 'draft': True}
    monkeypatch.setattr(common_release_job, 'draft', draft)
    monkeypatch.setattr(common_release_job, 'verify_draft', verify)
    first = continue_draft(job, config, public, app='rundows', authorized=True)
    signature = artifact.with_name(artifact.name + '.sig')
    original = signature.read_bytes(), signature.stat().st_mtime_ns
    second = continue_draft(job, config, public, app='rundows', authorized=True)
    assert calls == ['draft', 'verify', 'verify']
    assert first == second and first['published'] is False
    assert (signature.read_bytes(), signature.stat().st_mtime_ns) == original
    assert inspect_job(job, app='rundows', trusted_key=public)['verified_steps'] == [
        'source', 'test', 'build', 'sign']
    (job / 'tests.xml').write_text('changed')
    with pytest.raises(ValueError, match='kanıtları doğrulanamadı'):
        continue_draft(job, config, public, app='rundows', authorized=True)
    assert calls == ['draft', 'verify', 'verify']
