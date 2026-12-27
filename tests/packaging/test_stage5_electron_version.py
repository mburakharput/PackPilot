import json
import tomllib

from rust_release_version import prepare
from tests.packaging.test_rust_dynamic_release_version import write, snapshot


def test_rust_electron_version_is_retargeted_in_private_copy(tmp_path):
    root = tmp_path / 'src'
    write(root, 'Cargo.toml', '[package]\nname="native"\nversion="0.1.0"\n')
    write(root, 'src/main.rs', 'fn main(){}')
    write(root, 'Cargo.lock', 'version=3\n\n[[package]]\nname="native"\nversion="0.1.0"\n')
    write(root, 'packpilot-package.json', json.dumps({'rust': {'artifact': 'electron'}}))
    write(root, 'package.json', json.dumps({'name': 'ui', 'version': '0.1.0', 'build': {}}))
    write(root, 'package-lock.json', json.dumps({'name': 'ui', 'version': '0.1.0', 'lockfileVersion': 3, 'packages': {'': {'name': 'ui', 'version': '0.1.0'}}}))
    proof = prepare(root, '0.1.2')
    assert set(proof['files']) == {'Cargo.toml', 'Cargo.lock', 'package.json', 'package-lock.json'}
    assert tomllib.loads((root / 'Cargo.toml').read_text())['package']['version'] == '0.1.2'
    assert json.loads((root / 'package.json').read_text())['version'] == '0.1.2'
    assert not prepare(root, '0.1.2')['files']
