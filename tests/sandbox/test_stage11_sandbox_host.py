import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from packpilot_core.errors import IsolationError
from packpilot_core.services import sandbox_build as sb
from tests.sandbox.test_sandbox_and_links import fake_backend


@pytest.fixture
def inputs(tmp_path):
    source = tmp_path / 'source'
    sdk = tmp_path / 'sdk'
    source.mkdir()
    sdk.mkdir()
    (source / 'main.rs').write_text('fn main() {}')
    (sdk / 'compiler.exe').write_bytes(b'fixture tool; never executed')
    plan = dict(schema=1, source_sha256=sb.fingerprint(source), sdk_sha256=sb.fingerprint(sdk),
                tool='compiler.exe', args=['--release'], output_dir='dist', entry='Demo.exe', architecture='x64')
    return source, sdk, plan, tmp_path / 'candidate'


def test_follow_log_emits_newest_line_once(tmp_path):
    log = tmp_path / 'build.log'
    seen = []
    assert sb._follow_log(log, 0, seen.append) == 0
    log.write_bytes(b'compiling\nlinked\n')
    offset = sb._follow_log(log, 0, seen.append)
    assert seen == ['Sandbox günlüğü: linked']
    assert sb._follow_log(log, offset, seen.append) == offset
    assert seen == ['Sandbox günlüğü: linked']
    log.write_bytes(b'x')
    with pytest.raises(IsolationError, match='kısaldı'):
        sb._follow_log(log, offset, seen.append)


def test_user_profile_never_reaches_sandbox_cli(inputs, monkeypatch, tmp_path):
    home = tmp_path / 'profile'
    source = home / 'Desktop' / 'src'
    source.mkdir(parents=True)
    (source / 'main.rs').write_text('fn main() {}')
    monkeypatch.setattr(sb.Path, 'home', lambda: home)
    monkeypatch.setattr(sb.tempfile, 'gettempdir', lambda: str(tmp_path / 'scratch'))
    monkeypatch.setattr(sb, '_windows_cli', lambda: pytest.fail('WSB launch for a user profile'))
    plan = dict(inputs[2])
    plan['source_sha256'] = sb.fingerprint(source)
    with pytest.raises(IsolationError, match='profil'):
        sb.run_isolated_build(source, inputs[1], plan, inputs[3], approved=True)
    assert not inputs[3].exists()


def test_bad_product_version_rejected(inputs):
    plan = dict(inputs[2])
    plan['product_version'] = 'v1'
    with pytest.raises(IsolationError, match='sürümü'):
        sb._plan(plan)


def test_version_mismatch_is_not_a_candidate(inputs, monkeypatch, tmp_path):
    _, _, quarantines = fake_backend(monkeypatch, tmp_path)
    monkeypatch.setattr(sb, '_read_product_version', lambda path: '0.1.0')
    plan = dict(inputs[2])
    plan['product_version'] = '0.1.2'
    with pytest.raises(IsolationError, match='sürümü'):
        sb.run_isolated_build(inputs[0], inputs[1], plan, inputs[3], approved=True)
    assert not (inputs[3] / 'candidate.json').exists()
    shutil.rmtree(quarantines[0])


def test_matched_version_stays_untrusted(inputs, monkeypatch, tmp_path):
    fake_backend(monkeypatch, tmp_path)
    monkeypatch.setattr(sb, '_read_product_version', lambda path: '0.1.2')
    plan = dict(inputs[2])
    plan['product_version'] = '0.1.2'
    result = sb.run_isolated_build(inputs[0], inputs[1], plan, inputs[3], approved=True)
    assert result['product_version'] == '0.1.2' and result['product_version_verified'] is True
    assert result['entry_size'] == (inputs[3] / 'payload' / 'Demo.exe').stat().st_size
    assert len(result['entry_sha256']) == 64
    assert result['acceptance_verified'] is False and result['publication_authorized'] is False


def test_unversioned_candidate_does_not_claim_version(inputs, monkeypatch, tmp_path):
    fake_backend(monkeypatch, tmp_path)
    result = sb.run_isolated_build(*inputs, approved=True)
    assert result['product_version'] is None and result['product_version_verified'] is False
    assert result['entry_size'] > 0 and len(result['entry_sha256']) == 64


def test_old_windows_build_is_unsuitable_without_fallback(monkeypatch):
    monkeypatch.setattr(sb, '_host_platform', lambda: 'nt')
    monkeypatch.setattr(sb, '_host_windows_build', lambda: 22631)
    report = sb.assess_sandbox_host()
    assert report['suitable'] is False and report['host_fallback'] is False
    assert report['cpu_quota_supported'] is False and report['disk_quota_supported'] is False
    assert report['production_pipeline_bound'] is False and report['acceptance_verified'] is False


def test_feature_binary_gates_suitability(monkeypatch, tmp_path):
    monkeypatch.setattr(sb, '_host_platform', lambda: 'nt')
    monkeypatch.setattr(sb, '_host_windows_build', lambda: 26300)
    monkeypatch.setattr(sb, '_windows_cli', lambda: str(tmp_path / 'wsb.exe'))
    monkeypatch.setenv('SystemRoot', str(tmp_path))
    report = sb.assess_sandbox_host()
    assert report['suitable'] is False and report['host_fallback'] is False
    (tmp_path / 'System32').mkdir()
    (tmp_path / 'System32' / 'WindowsSandbox.exe').write_bytes(b'MZ')
    report = sb.assess_sandbox_host()
    assert report['suitable'] is True and report['acceptance_verified'] is False
    assert report['cpu_quota_supported'] is False and report['disk_quota_supported'] is False


def test_candidate_cannot_enter_expert_or_auto_mode():
    with pytest.raises(IsolationError, match='Uzman'):
        sb.bind_sandbox_candidate({'acceptance_verified': True, 'status': 'untrusted_candidate'})


def test_status_cli_does_not_launch():
    root = Path(__file__).resolve().parents[2]
    proc = subprocess.run(
        [sys.executable, str(root / 'tools' / 'run_sandbox_build.py'), 'status'],
        cwd=root, capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report['host_fallback'] is False
    assert report['cpu_quota_supported'] is False and report['disk_quota_supported'] is False
    assert report['production_pipeline_bound'] is False and report['acceptance_verified'] is False


@pytest.mark.parametrize('relative', [
    '.env', '.env.production', '.npmrc', '.pypirc', '.netrc',
    'id_rsa', 'id_ed25519', 'credentials.json', 'service-account.json',
    'keys/signing.pfx', 'certs/publisher.pem', '.ssh/known_hosts',
    '.aws/config', '.azure/profile.json', '.kube/config',
])
def test_sensitive_credentials_are_rejected_from_sandbox_inputs(tmp_path, relative):
    root = tmp_path / 'input'
    root.mkdir()
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('placeholder; not a real credential', encoding='utf-8')
    with pytest.raises(IsolationError, match='kimlik bilgisi'):
        sb.fingerprint(root)


def test_empty_sensitive_profile_directories_are_rejected(tmp_path):
    root = tmp_path / 'input'
    (root / '.ssh').mkdir(parents=True)
    with pytest.raises(IsolationError, match='kimlik bilgisi'):
        sb.fingerprint(root)
