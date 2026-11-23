"""Brand rename: new signed releases use PackPilot; legacy installed policy remains readable."""
import json
from pathlib import Path
from common_updater_compatibility import required_assets, check_updater
from update_manifest import manifest_bytes
from secure_update import load_policy


def test_new_packpilot_assets_and_signed_manifest_shape(tmp_path):
    artifact = tmp_path / 'PackPilot-1.3.26-64bit.exe'
    artifact.write_bytes(b'test-only-artifact')
    assets = required_assets('packpilot', '1.3.26')
    assert assets == ('PackPilot-1.3.26-64bit.exe',
                      'PackPilot-1.3.26-manifest.json',
                      'PackPilot-1.3.26-manifest.json.sig')
    payload = json.loads(manifest_bytes(artifact, 'packpilot', '1.3.26'))
    assert payload['app'] == 'PackPilot'
    assert payload['tag'] == 'PackPilot-v1.3.26'
    assert check_updater('packpilot','1.3.26', 'PackPilot-v1.3.26', assets).compatible
    assert not check_updater('packpilot','1.3.26','Package-Pilotage-v1.3.26',assets).compatible


def test_embedded_policy_new_brand_and_old_install_policy_accepted(tmp_path):
    source_policy, _ = load_policy(Path(__file__).resolve().parents[1] / 'update-policy.json')
    assert source_policy['app'] == 'PackPilot'
    legacy = {**source_policy, 'app': 'Package-Pilotage'}
    (tmp_path / source_policy['public_key']).write_bytes(
        (Path(__file__).resolve().parents[1] / source_policy['public_key']).read_bytes())
    p = tmp_path / 'update-policy.json'
    p.write_text(json.dumps(legacy), encoding='utf-8')
    loaded, _ = load_policy(p)
    assert loaded['app'] == 'Package-Pilotage'
