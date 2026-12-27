import pytest

from rust_special_adapter import detect
from rust_windows_adapter import inspect
from tests.packaging.test_rust_dynamic_release_version import write


def dioxus(root, features):
    write(root, 'Cargo.toml', '[package]\nname="dx"\nversion="0.1.0"\n[dependencies]\ndioxus = { version = "0.6", features = [' + ','.join(f'"{f}"' for f in features) + '] }\n')
    write(root, 'Cargo.lock', 'version=3\n\n[[package]]\nname="dx"\nversion="0.1.0"\n')
    write(root, 'src/main.rs', 'fn main(){}')
    write(root, 'Dioxus.toml', '[application]\nname="dx"\n')
    return root


def test_dioxus_desktop_fullstack_is_a_plain_cargo_exe(tmp_path):
    root = dioxus(tmp_path / 'a', ['desktop', 'fullstack'])
    assert detect(root) is None
    rows, _, _ = inspect(root)
    assert [row['name'] for row in rows] == ['dx']


def test_dioxus_web_fullstack_is_refused_with_actionable_message(tmp_path):
    from rust_special_adapter import plan
    root = dioxus(tmp_path / 'b', ['web', 'fullstack'])
    mode = detect(root)
    with pytest.raises(ValueError, match='desktop'):
        plan(root, tmp_path / 'out', mode or 'dioxus-web', None, {})
