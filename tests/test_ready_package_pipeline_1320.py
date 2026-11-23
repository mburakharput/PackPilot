import shutil
import subprocess
from pathlib import Path

import pytest
pytestmark = pytest.mark.usefixtures("registered_test_apps")
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from build_receipt import sha256
from common_job_workspace import create, record, state
from ready_package_pipeline import candidate_for_package, resume


@pytest.fixture
def signed_job(tmp_path):
    job = create(tmp_path / 'Jobs', 'rundows', '1.2.3')
    source = job / 'source'
    (source / 'main.py').write_text('print("fixture")')
    (source / 'tests').mkdir()
    (source / 'tests' / 'test_fixture.py').write_text('def test_fixture():\n    assert True\n')
    def git(*args):
        return subprocess.run(['git', *args], cwd=source, check=True,
            capture_output=True, text=True).stdout.strip()
    git('init')
    git('add', '.')
    git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-m', 'fixture')
    commit = git('rev-parse', 'HEAD')
    record(job, 'source', {'commit': commit})
    from test_recipes import describe
    report = job / 'tests.xml'
    report.write_text('<testsuite><testcase name="synthetic-fixture"/></testsuite>')
    record(job, 'test', {'commit': commit, 'report': report.name, 'sha256': sha256(report),
        'tests': 1, 'recipe': describe(source, 'rundows', '1.2.3')})
    artifact = job / 'output' / 'RunDows-1.2.3-Setup-x64.exe'
    pe = bytearray(256)
    pe[:2] = b'MZ'
    pe[60:64] = (128).to_bytes(4, 'little')
    pe[128:132] = b'PE\x00\x00'
    artifact.write_bytes(pe)
    from common_artifact_receipt import create as receipt
    from tests.schema2_fixture import store_windows_candidate
    record(job, 'build', {'artifact': artifact.name,
        'receipt': (store_windows_candidate(artifact, 'rundows', '1.2.3', commit=commit) and receipt(artifact, 'rundows', '1.2.3', commit=commit))})
    private = Ed25519PrivateKey.generate()
    secret, public = tmp_path / 'private.pem', tmp_path / 'trusted.pem'
    secret.write_bytes(private.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    public.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo))
    from signing_manager import enroll_key, fingerprint
    config = tmp_path / 'signing.json'
    enroll_key(config, 'rundows', secret, fingerprint(private))
    from common_job_sign import execute
    execute(job, config, public)
    return job, artifact, config, public


def test_copied_package_binds_exact_signed_job_without_stage_promotion(signed_job, tmp_path):
    job, artifact, config, public = signed_job
    copied = tmp_path / artifact.name
    shutil.copy2(artifact, copied)
    before = state(job)
    result = candidate_for_package(copied, job.parent, app='rundows', trusted_key=public)
    assert result['job'] == str(job)
    assert result['verified_steps'] == ['source', 'test', 'build', 'sign']
    assert result['next'] == 'draft'
    assert result['release_eligible'] is False and result['published'] is False
    assert state(job) == before


@pytest.mark.parametrize('damage', ['artifact', 'test-report', 'source', 'signature', 'wrong-key', 'receipt-commit'])
def test_tampered_or_untrusted_evidence_never_continues(signed_job, tmp_path, damage):
    job, artifact, config, public = signed_job
    copied = tmp_path / artifact.name
    shutil.copy2(artifact, copied)
    if damage == 'artifact':
        copied.write_bytes(b'tampered')
    elif damage == 'test-report':
        (job / 'tests.xml').write_text('<testsuite/>')
    elif damage == 'source':
        (job / 'source' / 'main.py').write_text('changed')
    elif damage == 'signature':
        artifact.with_name(artifact.name + '.sig').write_bytes(bytes(64))
    elif damage == 'wrong-key':
        public = tmp_path / 'wrong.pem'
        public.write_bytes(Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    else:
        data = state(job)['steps']['build']
        data['receipt']['source_commit'] = 'b' * 40
        record(job, 'build', data)
    with pytest.raises(ValueError, match='kanıtları bulunamadı'):
        candidate_for_package(copied, job.parent, app='rundows', trusted_key=public)
    assert 'draft' not in state(job)['steps']


def test_history_flags_and_forged_success_are_not_proof(tmp_path):
    job = create(tmp_path / 'Jobs', 'rundows', '1.2.3')
    artifact = tmp_path / 'RunDows-1.2.3-Setup-x64.exe'
    artifact.write_bytes(b'unsigned')
    for step in ('source', 'test', 'build', 'sign'):
        record(job, step, {'verified': True})
    with pytest.raises(ValueError):
        candidate_for_package(artifact, job.parent, app='rundows', trusted_key='fake.pem')
    assert set(job.parent.glob('job-*')) == {job, job.parent / (job.name + '.owner.json')}


def test_ambiguous_jobs_require_explicit_choice(signed_job):
    job, artifact, config, public = signed_job
    other = create(job.parent, 'rundows', '1.2.3')
    shutil.copytree(job / 'source', other / 'source', dirs_exist_ok=True)
    shutil.copytree(job / 'output', other / 'output', dirs_exist_ok=True)
    shutil.copy2(job / 'tests.xml', other / 'tests.xml')
    from test_recipes import describe
    steps = state(job)['steps']
    for stage in ('source', 'test', 'build', 'sign'):
        evidence = steps[stage]
        if stage == 'test':
            evidence = {**evidence, 'recipe': describe(other / 'source', 'rundows', '1.2.3')}
        record(other, stage, evidence)
    with pytest.raises(ValueError, match='Birden fazla'):
        candidate_for_package(artifact, job.parent, app='rundows', trusted_key=public)
    selected = candidate_for_package(artifact, job.parent, app='rundows', trusted_key=public, job=job)
    assert selected['job'] == str(job)


def test_explicit_approval_precedes_any_work(tmp_path):
    with pytest.raises(ValueError, match='açık onay'):
        resume('not-read.exe', tmp_path / 'Jobs', 'config', 'key', app='rundows')


def test_resume_uses_shared_engine_inside_job_lock(signed_job, monkeypatch):
    job, artifact, config, public = signed_job
    import automatic_draft_pipeline
    calls = []
    def shared(jobs, app, version, settings, key, **kwargs):
        assert (job / '.operation.lock').is_file()
        assert kwargs == {'job': str(job), 'authorized': True}
        calls.append((app, version))
        return {'draft': True, 'published': False, 'remote_verified': True}
    monkeypatch.setattr(automatic_draft_pipeline, 'prepare', shared)
    result = resume(artifact, job.parent, config, public, app='rundows', authorized=True)
    assert result['published'] is False and calls == [('rundows', '1.2.3')]
    assert not (job / '.operation.lock').exists()


def test_active_job_and_published_job_are_not_reused(signed_job, monkeypatch):
    job, artifact, config, public = signed_job
    import automatic_draft_pipeline
    monkeypatch.setattr(automatic_draft_pipeline, 'prepare', lambda *a, **k: pytest.fail('unexpected mutation'))
    (job / '.operation.lock').write_text('other-operation')
    with pytest.raises(ValueError, match='kullanımda'):
        resume(artifact, job.parent, config, public, app='rundows', authorized=True)
    (job / '.operation.lock').unlink()
    record(job, 'publish', {'verified': True})
    with pytest.raises(ValueError):
        candidate_for_package(artifact, job.parent, app='rundows', trusted_key=public)
