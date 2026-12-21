"""Real external signing steps are chronological; evidence gates remain separate."""
import hashlib
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from external_signing_journal import EXTERNAL_SIGN_STAGES, stage_message, completed_external_signature
from operation_result_summary import stage_summary
from signing_manager import generate_unique_key
from expert_stage_gate import evidence

ROOT = Path(__file__).resolve().parents[1]


def _run_sign(tmp_path, expected):
    cfg = tmp_path / 'keys.json'
    app = 'external-packpilot-deneme'
    generate_unique_key(cfg, app, tmp_path / 'demo.key')
    artifact = tmp_path / 'packpilot-deneme-1.0.0.exe'
    artifact.write_bytes(b'MZ' + b'example'*100)
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    command = [sys.executable, str(ROOT / 'src/signing/signing_cli.py'),
               '--config', str(cfg), '--app', app, '--artifact', str(artifact),
               '--expected-sha256', digest if expected else '0' * 64,
               '--external-journal']
    proc = subprocess.run(command, capture_output=True, text=True, cwd=ROOT, timeout=15)
    return proc, artifact, digest


def test_external_signing_emits_six_observed_steps_and_proof(tmp_path):
    result, artifact, digest = _run_sign(tmp_path, True)
    assert result.returncode == 0, result.stdout + result.stderr
    lines = result.stdout.splitlines()
    observed = [line for line in lines if line.startswith('[')]
    assert observed == [stage_message(i) for i in range(1, 7)]
    assert 'EXPERT_LOCAL_SIGNATURE=' in result.stdout
    assert artifact.with_name(artifact.name + '.sig').exists()
    stages = stage_summary(lines, 0, EXTERNAL_SIGN_STAGES, preserve_titles=True)
    assert len(stages) == 6
    assert [(s['title'], s['status']) for s in stages] == [
        (title, 'Tamamlandı') for title in EXTERNAL_SIGN_STAGES]


def test_external_signing_bad_digest_never_starts_signing(tmp_path):
    result, artifact, _ = _run_sign(tmp_path, False)
    assert result.returncode != 0
    lines = result.stdout.splitlines()
    assert stage_message(4) in lines
    assert stage_message(5) not in lines
    assert not artifact.with_name(artifact.name + '.sig').exists()
    stages = stage_summary(lines, 1, EXTERNAL_SIGN_STAGES, preserve_titles=True)
    assert stages[3]['status'] == 'Başarısız'
    assert stages[4]['status'].startswith('Başlamadı')


def test_external_success_is_local_only_and_needs_verification():
    pending = {'external': True, 'artifact': 'a.exe', 'sha256': '0' * 64, 'app': 'external-a'}
    assert completed_external_signature(pending, 0, True)
    assert not completed_external_signature(pending, 0, False)
    assert not completed_external_signature(pending, 1, True)
    assert not completed_external_signature({'external': False}, 0, True)


def test_external_signature_marks_only_signing_stage_not_prior_evidence():
    # No selected source, tests, build, package, or release proof.
    context = ('', '', '', '')
    host = SimpleNamespace(
        _expert_profile_context=lambda: context,
        _expert_source_pending=False, _source_component_required=False,
        _expert_source_error=False, _expert_source_checked_context=None,
        _expert_source_commit='', _expert_configuration_checked_context=None,
        _expert_package_customization_verified=None, _expert_last_test=None,
        _expert_build_verified_context=None, _expert_sign_verified_context=None,
        _expert_recovered_signed=None,
        _expert_external_signed=('a.exe', '0'*64, 'external-a'))
    gates = evidence(host)
    assert gates['expert-sign'] is True
    assert all(gates[key] is False for key in (
        'expert-source', 'expert-config', 'expert-customize', 'expert-test',
        'expert-build', 'expert-package', 'expert-release'))
