"""Offline integration of the current generic managed-job trust boundary.

Legacy registered-application workflow execution was retired. These tests use
actual generic job ownership and evidence verification, not the legacy builder.
They do not claim to be a live Windows installation or remote publication test.
"""
import pytest
from build_receipt import sha256
from common_job_workspace import state
from managed_job_evidence import inspect_job
import generic_job_evidence as evidence


@pytest.fixture
def managed_context(tmp_path):
    source = tmp_path / 'project'
    source.mkdir()
    (source / 'main.py').write_text('print("verified source")\n', encoding='utf-8')
    context = evidence.begin(tmp_path / 'Jobs', source, '1.2.3', 'python',
                             {'app_id': 'test.example.integration', 'name': 'Example'},
                             emit=lambda _: None)
    return context


def make_artifact(tmp_path, context):
    artifact = tmp_path / 'Example-1.2.3-Portable-x64.exe'
    pe = bytearray(256)
    pe[:2] = b'MZ'
    pe[60:64] = (128).to_bytes(4, 'little')
    pe[128:132] = b'PE\x00\x00'
    artifact.write_bytes(pe)
    receipt = {'schema': 2, 'artifact': artifact.name, 'sha256': sha256(artifact),
               'source_sha256': context['sha256'], 'version': '1.2.3',
               'tests_passed': True, 'published': False,
               'delivery': {'app_id': 'test.example.integration', 'name': 'Example',
                            'version': '1.2.3', 'format': 'portable'}}
    return artifact, receipt


def test_dirty_sources_block_build_even_with_previous_test_success(managed_context, tmp_path):
    context = managed_context
    token = evidence.ACTIVE.set(context)
    try:
        evidence.command_passed('doctest', ['python', '-m', 'doctest', 'main.py'])
    finally:
        evidence.ACTIVE.reset(token)
    artifact, receipt = make_artifact(tmp_path, context)
    (context['source'] / 'main.py').write_text('changed after tests\n', encoding='utf-8')
    with pytest.raises(ValueError):
        evidence.finish(context, artifact, receipt, tested=True)
    assert 'build' not in state(context['job'])['steps']
    assert inspect_job(context['job'])['release_eligible'] is False


def test_failed_or_missing_test_proof_never_grants_release(managed_context, tmp_path):
    context = managed_context
    artifact, receipt = make_artifact(tmp_path, context)
    # A boolean in a package manifest alone is not a passing executed test.
    job = evidence.finish(context, artifact, receipt, tested=True)
    inspected = inspect_job(job)
    assert inspected['verified_steps'] == ['source', 'build']
    assert inspected['release_eligible'] is False
    from common_release_job import release_plan
    with pytest.raises(ValueError, match='yayın kapalı'):
        release_plan(job)


def test_offline_artifact_tampering_blocks_sign_and_publish(managed_context, tmp_path):
    context = managed_context
    token = evidence.ACTIVE.set(context)
    try:
        evidence.command_passed('doctest', ['python', '-m', 'doctest', 'main.py'])
    finally:
        evidence.ACTIVE.reset(token)
    artifact, receipt = make_artifact(tmp_path, context)
    job = evidence.finish(context, artifact, receipt, tested=True)
    assert inspect_job(job)['verified_steps'] == ['source', 'test', 'build']
    from common_job_sign import execute as sign
    from common_release_job import release_plan
    with pytest.raises(ValueError, match='sözleşmesi'):
        sign(job, 'not-a-key', 'not-a-trusted-public-key')
    with pytest.raises(ValueError, match='yayın kapalı'):
        release_plan(job)
    managed_artifact = job / 'output' / state(job)['steps']['build']['artifact']
    managed_artifact.write_bytes(b'tampered')
    assert inspect_job(job)['verified_steps'] == ['source', 'test']
    assert inspect_job(job)['release_eligible'] is False
