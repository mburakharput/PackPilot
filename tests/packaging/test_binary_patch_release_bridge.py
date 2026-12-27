"""r401 shared, local-only build path. No network/installer authorization."""
from tests.helpers.paths import contract_anchor
import json
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
import pytest
from self_binary_patch_bundle import build_binary_patch_candidate
from binary_patch_release_bridge import read_build_plan
from tools.binary_patch_release_bridge import main


def fixture_plan(tmp_path):
    old, new, keys, candidate, output = [tmp_path / name for name in ('old', 'new', 'keys', 'candidate', 'output')]
    for path in (old, new, keys, candidate, output):
        path.mkdir()
    (old / 'PackPilot.exe').write_bytes(b'MZ-old' * 20)
    (new / 'PackPilot.exe').write_bytes(b'MZ-new' * 20)
    key = Ed25519PrivateKey.generate()
    private, pub = keys / 'private.pem', keys / 'public.pem'
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    pub.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                  serialization.PublicFormat.SubjectPublicKeyInfo))
    archive, manifest, sig = build_binary_patch_candidate(
        old_root=old, new_root=new, base_version='1.3.24', target_version='1.3.25',
        signing_private_key=private, pinned_public_key=pub, output_dir=candidate)
    doc = dict(schema=1, kind='packpilot-local-binary-exe-build', app_id='packpilot',
               candidate_zip=str(archive), candidate_manifest=str(manifest),
               candidate_signature=str(sig), pinned_public_key=str(pub),
               signing_private_key=str(private), output_dir=str(output),
               publisher_thumbprint='A' * 40)
    plan = tmp_path / 'plan.json'
    plan.write_text(json.dumps(doc), encoding='utf-8')
    return plan, doc


def test_plan_inspects_signed_candidate_without_creating_exe(tmp_path):
    plan, doc = fixture_plan(tmp_path)
    _, report = read_build_plan(plan)
    assert report['file_count'] == 1
    assert report['base_version'] == '1.3.24'
    assert report['installation_enabled'] is False
    assert report['publication_authorized'] is False
    assert not list(Path(doc['output_dir']).iterdir())
    assert main(['inspect', '--plan', str(plan)]) == 0


def test_wrong_app_and_extra_fields_rejected(tmp_path):
    plan, doc = fixture_plan(tmp_path)
    doc['app_id'] = 'kapcatch'
    plan.write_text(json.dumps(doc), encoding='utf-8')
    with pytest.raises(ValueError, match='PackPilot'):
        read_build_plan(plan)
    doc['app_id'] = 'packpilot'
    doc['publish'] = True
    plan.write_text(json.dumps(doc), encoding='utf-8')
    with pytest.raises(ValueError, match='alanları'):
        read_build_plan(plan)


def test_bad_signature_rejected(tmp_path):
    plan, doc = fixture_plan(tmp_path)
    Path(doc['candidate_signature']).write_bytes(b'wrong')
    with pytest.raises(Exception):
        read_build_plan(plan)


def test_missing_explicit_build_confirmation(tmp_path):
    plan, doc = fixture_plan(tmp_path)
    with pytest.raises(SystemExit) as exc:
        main(['build', '--plan', str(plan)])
    assert exc.value.code == 2
    assert not list(Path(doc['output_dir']).iterdir())


def test_gui_has_local_only_build_entry_and_shared_cli():
    panel = Path(__file__).resolve().parents[2] / 'src/ui/release_center_panel.py'
    from ui_contract_sources import read_release_sources
    text = read_release_sources(contract_anchor(__file__))
    assert 'binary_patch_build_button' in text
    assert 'from local_binary_patch_ui import build_local_binary_patch_exe' in text
    ui = (panel.parents[2] / 'src/signing/local_binary_patch_ui.py').read_text(encoding='utf-8')
    assert "'--confirm-local-build'" in ui
    assert 'host._launch' in ui
