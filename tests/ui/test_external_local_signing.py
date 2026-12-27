from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
import hashlib
import pytest

from external_local_signing import (external_signing_identity, suggest_external_identity, inspect_external_artifact,
                                    ExternalArtifactError, verify_external_local_signature)
from signing_manager import generate_unique_key, sign_artifact


def test_external_identity_separate_namespace():
    assert external_signing_identity('demo_app') == 'external-demo_app'
    for name in ['', '../abc', 'A B', 'a/b', 'ğüşi', 'a' * 65]:
        with pytest.raises(ExternalArtifactError):
            external_signing_identity(name)


def test_external_artifact_protects_path_and_empty(tmp_path):
    exe = tmp_path / 'demo.exe'
    exe.write_bytes(b'MZ' + b'original'*9)
    path, digest = inspect_external_artifact(exe)
    assert path == exe and digest == hashlib.sha256(exe.read_bytes()).hexdigest()
    empty = tmp_path / 'empty.zip'; empty.touch()
    with pytest.raises(ExternalArtifactError):
        inspect_external_artifact(empty)
    wrong = tmp_path / 'data.txt'; wrong.write_bytes(b'hi')
    with pytest.raises(ExternalArtifactError):
        inspect_external_artifact(wrong)
    linked = tmp_path / 'linked.exe'
    try:
        linked.symlink_to(exe)
    except (OSError, NotImplementedError):
        return
    with pytest.raises(ExternalArtifactError):
        inspect_external_artifact(linked)


def test_external_signature_requires_real_key_and_exact_file(tmp_path):
    cfg = tmp_path / 'keys.json'
    app = external_signing_identity('sample')
    generate_unique_key(cfg, app, tmp_path / 'sample.key')
    artifact = tmp_path / 'example.exe'; artifact.write_bytes(b'MZ' + b'payload'*10)
    _, digest = inspect_external_artifact(artifact)
    signed = sign_artifact(cfg, app, artifact)
    pending = {'artifact': str(artifact), 'sha256': digest, 'config': str(cfg), 'app': app}
    proof = {'artifact': str(artifact), 'sha256': digest,
             'signature': signed['signature'], 'app': app, 'fingerprint': signed['fingerprint']}
    assert verify_external_local_signature(pending, proof) is True
    artifact.write_bytes(artifact.read_bytes()+b'tampered')
    with pytest.raises(ExternalArtifactError):
        verify_external_local_signature(pending, proof)


def test_external_signature_rejects_swapped_proof(tmp_path):
    cfg = tmp_path / 'keys.json'; app = external_signing_identity('test')
    generate_unique_key(cfg, app, tmp_path / 'test.key')
    artifact = tmp_path / 'example.zip'; artifact.write_bytes(b'PK' + b'hello')
    _, digest = inspect_external_artifact(artifact)
    signed = sign_artifact(cfg, app, artifact)
    pending = {'artifact': str(artifact), 'sha256': digest, 'config': str(cfg), 'app': app}
    bad = {'artifact': str(artifact), 'sha256': digest, 'app': 'external-other',
           'signature': signed['signature'], 'fingerprint': signed['fingerprint']}
    with pytest.raises(ExternalArtifactError):
        verify_external_local_signature(pending, bad)


def test_external_sign_identity_suggestion():
    assert suggest_external_identity('PackPilot-Deneme-1.0.0.exe') == 'packpilot-deneme'
    assert suggest_external_identity('Kapcatch-1.0.0-64bit.exe') == 'kapcatch'
    assert suggest_external_identity('Video_Rip_Studio-v2.3.1.zip') == 'video-rip-studio'
    assert suggest_external_identity('My-Tool.exe') == 'my-tool'
    assert suggest_external_identity('123.exe') == '123'
    assert suggest_external_identity('---.zip') == 'uygulama'
    assert len(suggest_external_identity('a'*120+'.exe')) <= 64


def test_external_sign_prompt_has_editable_filename_suggestion():
    source = read_window_sources(contract_anchor(__file__))
    assert 'QLineEdit.EchoMode.Normal, suggest_external_identity(artifact)' in source
    assert source.count('preferred_signing_folder(self)') >= 2


def test_external_sign_operation_uses_validated_identity_without_registered_app():
    """An imported package must not be blocked by the registered-app selector."""
    main = read_window_sources(contract_anchor(__file__))
    operation = (Path(__file__).resolve().parents[2] / 'src/runner/worker_operation_start.py').read_text(encoding='utf-8-sig')
    assert "'Dış paketin yalnızca yerel Ed25519 imzalanması'," in main
    assert 'workflow_stages=EXTERNAL_SIGN_STAGES, release_app=app)' in main
    assert 'if not (generic or tool_diagnostics or release_app) and not self._require_application():' in operation
    assert "else release_app or APPLICATIONS[self.app_choice.currentText()])" in operation
