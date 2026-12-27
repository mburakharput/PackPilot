"""The eight dots share the same verified navigation evidence; no inferred success."""
from types import SimpleNamespace
import pytest
from expert_stage_status import ROUTES, progress_status
from expert_verified_signing import verified_current_build, verify_local_sign_result


def test_all_eight_dots_are_mapped():
    values = {route: False for route in ROUTES}
    assert progress_status(values) == (False,) * 8
    values.update({route: True for route in ROUTES[0:6]})
    assert progress_status(values) == (True,) * 6 + (False, False)
    values['expert-sign'] = True
    assert progress_status(values)[6] is True
    assert progress_status(values)[7] is False


def test_build_evidence_rejects_stale_context_and_version():
    class Host:
        _expert_build_verified_context = ('app', 'computer', '/old')
        _expert_build_verified_version = '1.0.0'
        version = SimpleNamespace(text=lambda: '1.0.0')
        _expert_build_verified_result = {'artifact': '/none', 'sha256': '0'*64}
        def _expert_profile_context(self): return ('app', 'computer', '/new')
    host = Host()
    with pytest.raises(ValueError, match='kaynak'):
        verified_current_build(host)
    host._expert_build_verified_context = host._expert_profile_context()
    host.version = SimpleNamespace(text=lambda: '2.0.0')
    with pytest.raises(ValueError, match='sürümü'):
        verified_current_build(host)


def test_missing_build_receipt_rejected():
    class Host:
        _expert_build_verified_context = ('app', 'computer', '/source')
        _expert_build_verified_version = '1.0.0'
        _expert_build_verified_result = None
        version = SimpleNamespace(text=lambda: '1.0.0')
        def _expert_profile_context(self): return self._expert_build_verified_context
    with pytest.raises(ValueError, match='makbuzu'):
        verified_current_build(Host())


def test_signing_requires_matching_context_before_touching_files():
    host = SimpleNamespace(_expert_profile_context=lambda: ('app', 'computer', '/src'))
    with pytest.raises(ValueError, match='kaynak'):
        verify_local_sign_result(host, {'context': ('app', 'computer', '/other')}, {})


def test_signing_cli_requires_exact_expected_digest(tmp_path, capsys):
    from signing_cli import main
    package = tmp_path/'package.zip'
    package.write_bytes(b'some bytes')
    assert main(['--config', str(tmp_path/'not-config'), '--app', 'app',
                 '--artifact', str(package), '--expected-sha256', '0'*64]) == 1
    assert 'doğrulanmış derleme' in capsys.readouterr().out


def test_local_signature_verifies_against_pinned_key_and_rejects_tampering(tmp_path, monkeypatch):
    from signing_manager import generate_unique_key, sign_artifact
    from expert_verified_signing import verify_local_sign_result
    from pathlib import Path
    cfg = tmp_path/'keys.json'
    generate_unique_key(cfg, 'demo', tmp_path/'demo.key')
    artifact = tmp_path/'Demo.exe'
    artifact.write_bytes(b'MZ' + b'actual build bytes for local test')
    digest = __import__('hashlib').sha256(artifact.read_bytes()).hexdigest()
    signed = sign_artifact(cfg, 'demo', artifact)
    context = ('demo', 'computer', '/src')
    host = SimpleNamespace(_expert_profile_context=lambda: context,
                           _expert_build_verified_context=context,
                           _expert_build_verified_version='1.0.0',
                           _expert_build_verified_result={'artifact': str(artifact), 'sha256': digest},
                           version=SimpleNamespace(text=lambda: '1.0.0'))
    monkeypatch.setattr('generic_exe.verified_result_receipt',
                        lambda result: (artifact, {'sha256': digest}))
    pending = {'context': context, 'artifact': str(artifact), 'sha256': digest,
               'app': 'demo', 'config': str(cfg)}
    proof = {'artifact': str(artifact), 'sha256': digest,
             'signature': signed['signature'], 'app': 'demo', 'fingerprint': signed['fingerprint']}
    assert verify_local_sign_result(host, pending, proof)
    artifact.write_bytes(b'tampered')
    from cryptography.exceptions import InvalidSignature
    with pytest.raises(InvalidSignature):
        verify_local_sign_result(host, pending, proof)
