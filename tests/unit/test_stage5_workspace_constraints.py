import tomllib

import pytest

from rust_release_version import prepare
from tests.packaging.test_rust_dynamic_release_version import write, snapshot


def workspace(root, requirement):
    write(root, 'Cargo.toml', '[workspace]\nmembers=["apps/a", "apps/b", "apps/c"]\n[workspace.package]\nversion="0.1.0"\n')
    write(root, 'apps/a/Cargo.toml', '[package]\nname="a"\nversion.workspace=true\n')
    write(root, 'apps/b/Cargo.toml', '[package]\nname="b"\nversion="0.1.0"\n[dependencies]\na = { path = "../a", version = "' + requirement + '" }\n')
    write(root, 'apps/c/Cargo.toml', '[package]\nname="c"\nversion="0.1.0"\n[dependencies]\nserde = "1"\n')
    for name in 'abc':
        write(root, f'apps/{name}/src/main.rs', 'fn main(){}')
    write(root, 'Cargo.lock', 'version=3\n\n[[package]]\nname="a"\nversion="0.1.0"\n\n[[package]]\nname="b"\nversion="0.1.0"\ndependencies=["a 0.1.0"]\n\n[[package]]\nname="c"\nversion="0.1.0"\n')


def test_stale_internal_requirement_is_retargeted_and_unrelated_untouched(tmp_path):
    root = tmp_path / 'src'
    workspace(root, '=0.1.0')
    before = snapshot(root)
    proof = prepare(root, '0.1.2', 'apps/a/Cargo.toml#a')
    assert set(proof['files']) == {'apps/a/Cargo.toml', 'apps/b/Cargo.toml', 'Cargo.lock'}
    dep = tomllib.loads((root / 'apps/b/Cargo.toml').read_text())['dependencies']['a']
    assert dep['version'] == '=0.1.2'
    assert snapshot(root)['apps/c/Cargo.toml'] == before['apps/c/Cargo.toml']


def test_compatible_requirement_is_left_alone(tmp_path):
    root = tmp_path / 'src'
    workspace(root, '0.1.0')
    proof = prepare(root, '0.1.2', 'apps/a/Cargo.toml#a')
    assert 'apps/b/Cargo.toml' not in proof['files']


def test_unsupported_requirement_is_rejected_without_changes(tmp_path):
    root = tmp_path / 'src'
    workspace(root, '>=0.1, <0.1.1')
    before = snapshot(root)
    with pytest.raises(ValueError, match='kısıtı'):
        prepare(root, '0.1.2', 'apps/a/Cargo.toml#a')
    assert snapshot(root) == before
