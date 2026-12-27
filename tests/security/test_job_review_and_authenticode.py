"""Durable job identity and non-destructive Authenticode candidate regressions.

SignTool/Windows trust responses are simulated. No real certificates or network.
"""
from pathlib import Path
import hashlib
import json
from types import SimpleNamespace

import pytest

from common_job_workspace import create, record, state
from packpilot_core.errors import SecurityError
from packpilot_core.services.job_review import review_managed_job
from packpilot_core.services import authenticode_candidate as auth
from packpilot_core.storage import locked_json_update
from tests.fixtures.pe_structure_fixture import structured_pe


def test_job_review_binds_distinct_job_identity_and_version(tmp_path):
    one = create(tmp_path / 'Jobs', 'packpilot', '1.3.29')
    two = create(tmp_path / 'Jobs', 'packpilot', '1.3.30')
    record(one, 'source', {'kind': 'test', 'source_sha256': 'a'*64})
    a = review_managed_job(one, app='packpilot', version='1.3.29')
    b = review_managed_job(two, app='packpilot', version='1.3.30')
    assert a['job_identity']['id'] != b['job_identity']['id']
    assert a['job_identity']['ledger_sha256'] != b['job_identity']['ledger_sha256']
    assert a['job_identity']['source_sha256'] == 'a'*64
    assert b['job_identity']['source_sha256'] is None
    assert not a['execution_authorized'] and not a['publication_authorized']
    assert not b['execution_authorized'] and not b['publication_authorized']
    with pytest.raises(ValueError):
        review_managed_job(one, version='1.3.30')


def test_locked_job_review_does_not_hash_unstable_files(tmp_path, monkeypatch):
    job = create(tmp_path / 'Jobs', 'packpilot', '1.3.29')
    record(job, 'source', {'kind':'test'})
    (job / '.operation.lock').write_text('previous process')
    import managed_job_evidence
    monkeypatch.setattr(managed_job_evidence, 'inspect_job', lambda *a,**k: pytest.fail('locked evidence inspected'))
    result = review_managed_job(job)
    assert result['verified_steps'] == []
    assert result['recovery']['next_action'] == 'operation-review'
    assert (job / '.operation.lock').read_text() == 'previous process'


def test_job_review_rejects_changed_ledger_during_review(tmp_path, monkeypatch):
    job = create(tmp_path / 'Jobs', 'packpilot', '1.3.29')
    import managed_job_evidence
    def inspect(path, **kwargs):
        record(path, 'source', {'kind':'different'})
        return dict(app='packpilot', version='1.3.29', path=str(path), recorded_steps=[], verified_steps=[], issues=[])
    monkeypatch.setattr(managed_job_evidence, 'inspect_job', inspect)
    with pytest.raises(ValueError, match='inceleme sırasında değişti'):
        review_managed_job(job)


def test_invalid_json_state_not_overwritten(tmp_path):
    path = tmp_path / 'state.json'
    path.write_text('["unexpected"]')
    with pytest.raises(ValueError):
        locked_json_update(path, lambda x: {'new': True})
    assert path.read_text() == '["unexpected"]'


@pytest.fixture
def auth_case(tmp_path, monkeypatch):
    src = tmp_path / 'original.exe'
    src.write_bytes(structured_pe())
    dest = tmp_path / 'candidate.exe'
    tool = tmp_path / 'signtool.exe'
    tool.write_bytes(b'test-only')
    monkeypatch.setattr(auth, '_windows_available', lambda: True)
    return src, dest, tool, dict(source=src, destination=dest, signtool=tool,
                                certificate_thumbprint='a'*40, confirmed=True)


@pytest.mark.parametrize('scenario', ['success', 'sign_failed', 'verify_warning', 'wrong_cert', 'no_change', 'collision', 'source_changed'])
def test_authenticode_candidate_never_changes_original_or_overwrites(auth_case, monkeypatch, scenario):
    src, dest, tool, kwargs = auth_case
    original = src.read_bytes()
    commands = []
    def run(cmd, **kw):
        commands.append(cmd)
        path = Path(cmd[-1])
        assert path != src and path != dest
        if cmd[1] == 'sign':
            assert cmd[cmd.index('/sha1')+1] == 'A'*40
            assert cmd[cmd.index('/tr')+1].startswith('https://')
            if scenario != 'no_change':
                with path.open('ab') as stream: stream.write(b'test-signature')
            if scenario == 'source_changed': src.write_bytes(original + b'outside-change')
            return SimpleNamespace(returncode=1 if scenario=='sign_failed' else 0, stdout='')
        assert '/pa' in cmd and '/tw' in cmd and '/all' in cmd
        return SimpleNamespace(returncode=2 if scenario=='verify_warning' else 0, stdout='')
    def cert(path, thumbprint, **kwargs):
        if scenario == 'wrong_cert': raise SecurityError('wrong cert')
        if scenario == 'collision': dest.write_bytes(b'other process')
    monkeypatch.setattr(auth.subprocess,'run',run)
    monkeypatch.setattr(auth,'_verify_windows_certificate',cert)
    if scenario == 'success':
        result = auth.prepare_authenticode_candidate(**kwargs)
        assert result['authenticode_verified'] is True
        assert not result['ed25519_verified'] and not result['publication_authorized']
        assert result['sha256'] == hashlib.sha256(dest.read_bytes()).hexdigest()
        assert result['original_sha256'] == hashlib.sha256(original).hexdigest()
    else:
        with pytest.raises(SecurityError): auth.prepare_authenticode_candidate(**kwargs)
        if scenario == 'collision': assert dest.read_bytes() == b'other process'
        else: assert not dest.exists()
    assert src.read_bytes() == (original + b'outside-change' if scenario=='source_changed' else original)
    assert not list(src.parent.glob('.pp-authenticode-*'))


@pytest.mark.parametrize('override', [{'confirmed': False}, {'confirmed':'yes'}, {'certificate_thumbprint':'a'*64}, {'timeout': True}])
def test_authenticode_bad_inputs_do_not_execute(auth_case, monkeypatch, override):
    src,dest,tool,kwargs=auth_case
    monkeypatch.setattr(auth.subprocess,'run',lambda *a,**k: pytest.fail('unexpected process'))
    with pytest.raises(SecurityError): auth.prepare_authenticode_candidate(**{**kwargs, **override})
    assert not dest.exists()


def test_authenticode_existing_output_and_managed_output_rejected(auth_case, monkeypatch):
    src,dest,tool,kwargs=auth_case
    monkeypatch.setattr(auth.subprocess,'run',lambda *a,**k: pytest.fail('unexpected process'))
    dest.write_bytes(b'keep')
    with pytest.raises(SecurityError): auth.prepare_authenticode_candidate(**kwargs)
    assert dest.read_bytes() == b'keep'
    job = create(src.parent / 'Jobs', 'packpilot', '1.3.29')
    with pytest.raises(SecurityError): auth.prepare_authenticode_candidate(**{**kwargs,'destination':job/'output'/'new.exe'})


@pytest.mark.parametrize('status,thumb,timestamp,expected', [('Valid','A'*40,True,True),('NotTrusted','A'*40,True,False),('Valid','B'*40,True,False),('Valid','A'*40,False,False)])
def test_windows_certificate_checks_all_three(tmp_path, monkeypatch, status, thumb, timestamp, expected):
    tool = tmp_path / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    tool.parent.mkdir(parents=True); tool.write_bytes(b'test-only')
    monkeypatch.setenv('SystemRoot', str(tmp_path))
    candidate = tmp_path / "a ' file.exe"
    candidate.write_bytes(b'demo')
    def run(cmd, **kw):
        assert kw['env']['PP_AUTHENTICODE_CANDIDATE'] == str(candidate)
        assert str(candidate) not in cmd[-1]
        return SimpleNamespace(returncode=0, stdout=json.dumps(dict(status=status, thumbprint=thumb, timestamp=timestamp)))
    monkeypatch.setattr(auth.subprocess,'run',run)
    if expected: auth._verify_windows_certificate(candidate,'A'*40,timeout=10)
    else:
        with pytest.raises(SecurityError): auth._verify_windows_certificate(candidate,'A'*40,timeout=10)


@pytest.mark.parametrize('scenario', ['matching', 'wrong_machine', 'failed', 'no_output'])
def test_msvc_target_requires_real_output_not_inventory(tmp_path, monkeypatch, scenario):
    from packpilot_core.services import toolchain_center as tc
    import windows_toolchain_inventory as inv
    vc = tmp_path / 'MSVC' / '14.40.1'
    binary = vc / 'bin' / 'Hostx64' / 'x64'
    sdk = tmp_path / 'Windows Kits' / '10'
    version = '10.0.26100.0'
    for directory in (binary, vc/'include', vc/'lib'/'x64',
                      *(sdk/'Include'/version/x for x in ('ucrt','shared','um')),
                      *(sdk/'Lib'/version/x/'x64' for x in ('ucrt','um'))):
        directory.mkdir(parents=True, exist_ok=True)
    for file in ('cl.exe','link.exe'):
        (binary/file).write_bytes(b'fixture')
    monkeypatch.setattr(tc,'_is_windows', lambda: True)
    monkeypatch.setattr(inv,'inspect_windows_toolchain',lambda arch: dict(
        msvc_candidates=[dict(version='14.40.1',host='Hostx64',path=str(binary))],
        sdk_candidates=[dict(version=version,path=str(sdk))]))
    monkeypatch.setenv('SystemRoot',str(tmp_path/'Windows'))
    monkeypatch.setenv('CL','inherited unsafe option')
    calls=[]
    def run(cmd,**kw):
        calls.append(cmd)
        assert 'CL' not in kw['env'] and '_CL_' not in kw['env']
        assert str(sdk/'Include'/version/'um') in kw['env']['INCLUDE']
        assert 'kernel32.lib' in cmd
        out=Path(next(x[4:] for x in cmd if x.startswith('/Fe:')))
        if scenario != 'no_output': out.write_bytes(structured_pe(0x14c if scenario=='wrong_machine' else 0x8664))
        return SimpleNamespace(returncode=1 if scenario=='failed' else 0,stdout='',stderr='')
    monkeypatch.setattr(tc.subprocess,'run',run)
    result=tc.check_architecture_compatibility('msvc','x64')
    assert result['compatible'] is (scenario=='matching')
    assert result['verified'] is (scenario in ('matching','wrong_machine'))
    assert result['msvc_version']=='14.40.1' and result['sdk_version']==version
    assert len(calls)==1


def test_msvc_off_windows_has_no_health_claim(monkeypatch):
    from packpilot_core.services import toolchain_center as tc
    monkeypatch.setattr(tc,'_is_windows',lambda:False)
    result=tc.check_architecture_compatibility('msvc','arm64')
    assert result['compatible'] is False and result['verified'] is False


def test_candidate_adoption_requires_verified_prefix_and_no_lease(tmp_path):
    from packpilot_core.services.job_review import require_reviewed_candidate
    job = create(tmp_path/'Jobs','packpilot','1.3.29')
    with pytest.raises(ValueError, match='kanıtları doğrulanamadı'):
        require_reviewed_candidate(job, app='packpilot', version='1.3.29')
    (job/'.operation.lock').write_text('interrupted')
    with pytest.raises(ValueError, match='işlem kilidini'):
        require_reviewed_candidate(job, app='packpilot', version='1.3.29')


def test_stage_display_cannot_show_green_after_upstream_proof_changes(tmp_path):
    from packpilot_core.services.execution_engine import UnifiedExecutionEngine
    engine = UnifiedExecutionEngine(None)
    source, config = tmp_path/'source.json', tmp_path/'config.json'
    source.write_bytes(b'source evidence'); config.write_bytes(b'config evidence')
    for route, path in [('expert-source',source),('expert-config',config)]:
        engine.record_stage(route,'completed',evidence_path=path,
                            evidence_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    assert [s.status for s in engine.stage_states()][:2] == ['completed','completed']
    source.write_bytes(b'changed')
    stages=engine.stage_states()
    assert [s.status for s in stages][:2] == ['failed','pending']
    assert stages[0].evidence_sha256 is None and stages[1].evidence_sha256 is None
    assert engine.progress_percent()==0
    assert engine.snapshot()['stages']['expert-config']['status']=='completed'  # historical ledger is preserved
